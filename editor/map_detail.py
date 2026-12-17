"""Indexed Unity 2021 player scenes for the offline map inspector (build 11797782)."""
import io
import hashlib
import os
import tempfile
import json
import re
import struct
from collections import Counter, defaultdict
from pathlib import Path
from catalog import sha
from stand import RESOURCE_CACHE, MOD, BUILD, PORTABLE
from locations import custom_map, patch_revision, source_fields
from model_preview import np, Image, MeshHandler


def vec(d, axes="xyz"):
    return [d[k] for k in axes]


def matrices(rows):
    x,y,z,w,px,py,pz,sx,sy,sz = rows.T
    result = np.zeros((len(rows),4,4), "<f4")
    result[:,0,:3] = np.stack((1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)),1)
    result[:,1,:3] = np.stack((2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)),1)
    result[:,2,:3] = np.stack((2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)),1)
    result[:,:3,:3] *= rows[:,None,7:10]
    result[:,:3,3] = rows[:,4:7]
    result[:,3,3] = 1
    return result


def placed_parts(opt):
    """Local transforms for puzzle pieces and a static train on the first route segment(s)."""
    for kind in ("block", "goal"):
        path = opt.get(kind+"_model_path_")
        if not path:
            continue
        scale = vec(opt["block_model_scale_"]) if kind == "block" else [1]*3
        for part in opt.get(kind+"_data_list_", []):
            yield dict(path=path, pos=vec(part["local_position_"]), scale=scale,
                       rot=vec(part["local_rotation_degree_"]) if "local_rotation_degree_" in part else [0]*3)
    if not opt.get("prefab_file_key_head_") or not opt.get("point_route_"):
        return
    points = np.array([vec(p["position_local_"]) for p in opt["point_route_"][0]["one_list_"]])
    index, distance = 0, 0.
    for i in range(opt["car_count_"]):
        while index+1 < len(points):
            delta = points[index+1]-points[index]
            length = float(np.linalg.norm(delta))
            if distance < length:
                pos = points[index]+delta*(distance/length)
                path = opt["prefab_file_key_center_" if i else "prefab_file_key_head_"]
                if path:
                    yield dict(path=path, pos=pos.tolist(), scale=[1]*3,
                               rot=[0, float(np.degrees(np.arctan2(-delta[0], -delta[2]))), 0])
                break
            distance -= length
            index += 1
        distance += opt["space_"]


def semantic(a, folder, map_id):
    rows = a.db.execute("select distinct asset from aliases where asset glob ?",
                        ("*/Game/Model/Map/"+folder+"/Locator/Locator.asset",)).fetchall()
    if not rows:
        return []
    info, obj = a.asset(max((s[0] for s in rows),key=patch_revision), "MonoBehaviour")
    treasure = {r["locate_"]:r for r in a.rows("DbTreasure")[1] if r["dungeon_id_"] == map_id}
    quests = defaultdict(list)
    for table in ("DbQuestMain", "DbQuestSkit", "DbQuestSub"):
        for q in a.rows(table)[1]:
            event = q["event_"]
            typ, (area, point) = event["locate_"]["timing_"], event["locate_"]["data_"]
            if area == map_id and typ in (1, 2, 3):
                quests["skit_event" if typ == 1 else "in",point].append(q["id_"])
    layout = defaultdict(list)
    for r in a.rows("DbNpcLayout")[1]:
        if r["dungeon_id_"] == map_id:
            layout[r["locate_"]].append(r)
    npc = {r["id_"]:r for r in a.rows("DbNpc")[1]}
    parts = {r["id_"]:r for r in a.rows("DbNpcParts")[1]}
    defaults = {"destroy_object":"gobj002_breakbox", "safe_area":"gobj003_safearea",
                "ladder":"gobj001_gimmickladder", "warp":"gobj005_warp"}
    result = []
    for gi,g in enumerate(obj.read_typetree()["map_locator_"]["locator_type_list_"]):
        for ri,r in enumerate(g["locator_type_"]):
            typ = next((k[5:-1] for k,v in r.items() if k.startswith("type_") and v), "unknown")
            options = r.get("type_"+typ+"_", [])
            number = r["number_"]
            item = dict(key=f"locator/{gi}/{ri}", number=number, locatorType=g["type_id_"], subtype=typ, name=r["name_"],
                        rot=vec(r["quaternion_"],"xyzw"), scale=vec(r["scale_"]), pos=vec(r["position_"]),
                        fields=json.dumps(options,ensure_ascii=False,indent=1), zones=[], models=[], parts=[],
                        quests=quests[typ,number], **source_fields(info))
            if typ == "treasure" and number in treasure:
                t = treasure[number]
                item.update(treasure=t["id_"], items=[dict(id=k,count=n) for k,n in zip(t["item_id_"],t["item_stock_"]) if k],
                            money=t["money_"], coins=t["disc_coin_"], table=a.rows("DbTreasure")[0]["asset"])
            for option,opt in enumerate(options):
                for k,v in opt.items():
                    if k.startswith("collider_") and isinstance(v,dict) and v.get("type_"):
                        item["zones"].append(dict(name=k,option=option,shape=v["type_"],center=vec(v["center_position_"]),
                            size=vec(v["size_"]),rotation=vec(v["rotation_"]),radius=v["radius_"],
                            height=v["height_"],direction=v["direction_"],trigger=bool(v["is_trigger_"])))
                if opt.get("model_path_"):
                    item["models"].append(opt["model_path_"])
                if typ in ("block_push", "closed_block", "rail"):
                    item["parts"].extend(placed_parts(opt))
                if typ in ("enemy","npc_walker") and len(options)==1 and len(opt.get("point_route_",[]))<=1:
                    route=next(iter(opt.get("point_route_",[])),{})
                    item["route"]=dict(direction=route.get("move_direction_",0),flags=route.get("route_bit_mode_",0),
                        speed=opt.get("speed_minimum_",0),maximum=opt.get("speed_maximum_",0),
                        points=[vec(p["position_local_"]) for p in route.get("one_list_",[])])
                if typ=="door":
                    item.update(mode=opt["open_type_"])
                if typ=="in":
                    item.update(mode=opt["out_type_"],destination=opt["dungeon_id_"],point=opt["dungeon_in_point_"],menu=opt["select_menu_group_id_"])
                if typ=="warp":
                    item["destination"]=opt["destination_warp_locator_"]
            if item["parts"]:
                item["models"]=sorted({part["path"] for part in item["parts"]})
            if not item["models"] and typ in defaults:
                item["models"].append("Assets/Project/AppData/Game/Model/Map/0000/Prefabs/"+defaults[typ]+"_0000.prefab")
                item["inferred"] = True
            if typ == "npc":
                item["npcIds"] = sorted({slot["npc_id_"] for slot in layout[number] if slot["npc_id_"] in npc})
                for slot in layout[number]:
                    record = npc.get(slot["npc_id_"])
                    if not record: continue
                    item["fields"] += "\nDbNpcLayout · " + json.dumps(slot,ensure_ascii=False,indent=1)
                    if record["database_chara_id_"]: continue
                    for part in record["npc_parts_id_"]:
                        if part not in parts: continue
                        p = parts[part]
                        model = "C%04d" % p["model_"]
                        suffix=f"/Game/Model/Chara/{model}/Prefab/{model}_{'HUD'[p['npc_parts_']]}_{p['color_']:03}.prefab"
                        matches=a.db.execute("select distinct asset from aliases where asset glob ?",("*"+suffix,))
                        item["models"].append(max((r[0] for r in matches),key=patch_revision,default="Assets/Project/AppData"+suffix))
                    item["table"] = "DbNpcLayout #"+str(slot["id_"])+" → DbNpc #"+str(slot["npc_id_"])
                    break
            result.append(item)
    return result


def prefabs(a, map_id, path):
    from model_preview import assembled
    locators = semantic(a, custom_map(a, map_id)["folder"], map_id)
    errors = {}
    with path.open("x", encoding="utf-8") as stream:
        for asset in sorted({p for loc in locators for p in loc["models"]}):
            try:
                scene = assembled(a, asset, [], saved_appearance=True)
                stream.write(asset+"\t"+json.dumps(scene, separators=(",",":"))+"\n")
            except Exception as exc:
                errors[asset] = str(exc)
    return errors


def mesh_arrays(mesh, resource):
    vd=mesh.m_VertexData
    n=vd.m_VertexCount
    raw=bytes(vd.m_DataSize)
    if not raw and mesh.m_StreamData and mesh.m_StreamData.size:
        stream=mesh.m_StreamData
        raw=memoryview(resource)[stream.offset:stream.offset+stream.size]
    channels=vd.m_Channels
    if n and len(raw)%n==0 and raw and channels[0].format==0 and all(c.stream==0 for c in channels if c.dimension):
        stride=len(raw)//n
        def attr(i, count):
            c=channels[i]
            return np.ndarray((n,count),'<f4' if c.format==0 else '<f2',raw,c.offset,
                              (stride,4 if c.format==0 else 2))
        points=attr(0,3)
        uv=attr(4,2) if len(channels)>4 and channels[4].dimension and channels[4].format in (0,1) else np.zeros((n,2))
        idx=bytes(mesh.m_IndexBuffer)
        parts=[np.frombuffer(idx,'<u4' if mesh.m_IndexFormat else '<u2',s.indexCount,s.firstByte).astype('<i4')+(s.baseVertex or 0)
               for s in mesh.m_SubMeshes if s.topology==0]
    else:
        handler=MeshHandler(mesh)
        handler.process()
        points=np.asarray(handler.m_Vertices)
        uv=np.asarray(handler.m_UV0) if handler.m_UV0 else np.zeros((len(points),2))
        parts=[np.asarray(t,dtype='<i4').ravel() for t in handler.get_triangles()]
    if not len(points) or not parts or any(len(t)%3 or (len(t) and t.max()>=len(points)) for t in parts):
        raise ValueError("Invalid triangle layout")
    return points,uv,parts


def resources(env, resource, out):
    meshes, materials, textures, scripts, errors = [], [], {}, {}, []
    for o in env.objects:
        try:
            if o.type.name=="MonoScript":
                scripts[o.path_id]=o.read().m_ClassName
            if o.type.name=="Mesh":
                mesh=o.read()
                p,uv,parts=mesh_arrays(mesh,resource)
                offset=out.tell()
                out.write(np.column_stack((p,uv[:,:2])).astype('<f4').tobytes())
                for part in parts: out.write(part.astype('<i4').tobytes())
                meshes.append(dict(id=o.path_id,name=mesh.m_Name,offset=offset,count=len(p),
                                   indices=[len(t) for t in parts],lo=p.min(0).tolist(),hi=p.max(0).tolist()))
            if o.type.name=="Material":
                m=o.read()
                mat=dict(id=o.path_id,name=m.m_Name)
                materials.append(mat)
                props=dict(m.m_SavedProperties.m_TexEnvs)
                layers=[props[k] for k in ("_BaseColorMap","_MainTex","_BaseMap","Texture2D_5488F152",
                        "_BaseColorMap_1","_BaseColorMap_2","_BaseColorMap_3") if k in props and props[k].m_Texture.path_id]
                prop=next((v for v in layers if len(layers)>1 and v.m_Texture.read().m_Name==m.m_Name+"_c"),
                          layers[0] if layers else None)
                if prop is None: continue
                key=prop.m_Texture.path_id
                if key not in textures:
                    tex=prop.m_Texture.read()
                    image=tex.image.convert("RGBA")
                    image.thumbnail((512,512),Image.Resampling.BILINEAR)
                    # WPF has no alpha-test shader. Keep cutout texels and remove mask-only alpha.
                    alpha=image.getchannel('A')
                    if alpha.getextrema()[0] < 8 and alpha.getextrema()[1]>180 and re.search("grass|leaf|tree|plant|flower|shrub|fence|wire|vine|bush|weed",m.m_Name,re.I):
                        image.putalpha(alpha.point(lambda x:255 if x>87 else 0))
                    else:
                        image=image.convert("RGB")
                    buf=io.BytesIO()
                    image.save(buf,"PNG",compress_level=1)
                    textures[key]=dict(offset=out.tell(),length=out.write(buf.getvalue()),texture=tex.m_Name)
                mat.update(textures[key],uv=[prop.m_Scale.x,prop.m_Scale.y,prop.m_Offset.x,prop.m_Offset.y])
        except Exception as e:
            errors.append(f"{o.type.name} #{o.path_id} · {e}")
    return meshes,materials,scripts,errors

def index_scene(a, c, member, raw, scripts, out):
    # The index offsets are used only for the authenticated 11797782 serialized member.
    integer=struct.Struct("<i").unpack_from
    def i(pos): return integer(raw,pos)[0]
    def rows(ty):
        return scene_rows(a,c,member,ty)
    names={}
    ids={}
    objects=list(rows("GameObject"))
    n=len(objects)
    # id, parent, name, active, mesh, material, material2, lod group, lod, collider, script, component, renderer
    data=np.zeros((n+1,13),'<i4')
    local=np.zeros((n+1,10),'<f4')
    for j,(pid,o,s,name) in enumerate(objects,1):
        ids[pid]=j
        data[j,0]=pid
        data[j,2]=names.setdefault(name or "GameObject",len(names))
        data[j,3]=raw[o+s-1]
    del objects
    transforms={0:0}
    parent=np.zeros(n+1,'<i4')
    values=struct.Struct('<10f').unpack_from
    for pid,o,s,_ in rows("Transform"):
        if s!=68+12*i(o+52): raise ValueError(f"Unknown Transform #{pid}")
        j=ids[i(o+4)]
        transforms[pid]=j
        local[j]=values(raw,o+12)
        parent[j]=i(o+s-8)
    data[:,1]=parent
    data[:,1]=[transforms[int(x)] for x in parent]
    world=matrices(local)
    world[0]=np.eye(4)
    data[0,3]=1
    ancestor=data[:,1].copy()
    for _ in range(16):
        ix=np.flatnonzero(ancestor)
        if not len(ix):break
        world[ix]=world[ancestor[ix]] @ world[ix]
        data[ix,3]&=data[ancestor[ix],3]
        ancestor[ix]=ancestor[ancestor[ix]]
    else: raise ValueError("Cycle in scene transforms")
    data[:,1]=data[data[:,1],0]
    renderers={}
    extra={}
    batches={}
    for pid,o,s,_ in rows("MeshRenderer"):
        j=ids[i(o+4)]
        renderers[pid]=j
        data[j,12]=pid
        count=i(o+68)
        if s!=144+12*count: raise ValueError(f"Unknown MeshRenderer #{pid}")
        if count: data[j,5]=i(o+76)
        if count>1: data[j,6]=i(o+88)
        if count>2: extra[pid]=[i(o+76+12*k) for k in range(count)]
        first,num=struct.unpack_from("<HH",raw,o+72+12*count)
        if num:
            batches[j]=(first,num)
            root=i(o+80+12*count)
            world[j]=world[transforms[root]] if root else np.eye(4)
        data[j,3]&=raw[o+12]
    for pid,o,s,_ in rows("MeshFilter"):
        j=ids[i(o+4)]
        data[j,4]=-(batches[j][0]+1) if j in batches else i(o+16)
    for pid,o,s,_ in rows("SkinnedMeshRenderer"):
        j=ids[i(o+4)]
        renderers[pid]=j
        data[j,12]=pid
        count=i(o+68)
        data[j,4]=i(o+132+count*12)
        if count: data[j,5]=i(o+76)
        data[j,3]&=raw[o+12]
    for pid,o,s,_ in rows("LODGroup"):
        pos=o+40
        for level in range(i(o+36)):
            for k in range(i(pos+8)):
                j=renderers.get(i(pos+16+k*12))
                if j: data[j,7:9]=(pid,level)
            pos+=12+12*i(pos+8)
        if pos!=o+s-4: raise ValueError(f"Unknown LOD #{pid}")
    for pid,o,s,_ in rows("MeshCollider"):
        j=ids[i(o+4)]
        data[j,9]=i(o+s-8)
    fields={}
    additional=defaultdict(list)
    for pid,o,s,_ in rows("MonoBehaviour"):
        j=ids.get(i(o+4))
        if not j: continue
        key=i(o+20)
        if data[j,11]:
            additional[str(data[j,0])].append([key,pid])
        else:
            data[j,10:12]=(key,pid)
        fields[str(pid)]={"m_Enabled":raw[o+12]} if not raw[o+12] else {}
        entry=fields[str(pid)]
        if s>32:
            kind=scripts.get(key)
            if kind=="MapEditTreeComponent":entry.update(save_type_=i(o+32))
            elif kind=="MapColliderComponent":entry.update(collider_type_=i(o+32),collider_number_=i(o+36))
            elif kind=="Volume":
                g,p,d,w=struct.unpack_from("<ifff",raw,o+32)
                entry.update(m_IsGlobal=g,priority=p,blendDistance=d,weight=w,sharedProfile=i(o+52))
            elif kind=="UniversalAdditionalLightData":
                entry.update(m_Version=i(o+32),m_UsePipelineSettings=raw[o+36],
                             m_AdditionalLightsShadowResolutionTier=i(o+40),m_LightLayerMask=i(o+44),
                             m_CustomShadowLayers=raw[o+48],m_ShadowLayerMask=i(o+52),
                             m_LightCookieSize=struct.unpack_from("<ff",raw,o+56),m_LightCookieOffset=struct.unpack_from("<ff",raw,o+64))
            else:entry["serialized"]=raw[o+32:o+s].hex()
        if not entry: del fields[str(pid)]
    offset=out.tell()
    packed=np.empty((n,25),'<i4')
    packed[:,:13]=data[1:]
    packed[:,13:]=world[1:,:3,:].reshape(n,12).view('<i4')
    out.write(packed.tobytes())
    return dict(names=list(names),count=n,offset=offset,fields={k:json.dumps(v,ensure_ascii=False) for k,v in fields.items()},
                scripts=scripts,extra=extra,renderers=len(renderers),additional=additional,
                components=int(np.count_nonzero(data[:,11]))+sum(map(len,additional.values())),
                batches=len(batches))


def scene_source(a,map_id):
    folder=custom_map(a,map_id)["folder"]
    files=a.db.execute("select distinct a.asset,c.path,c.sha256,c.id from aliases a join containers c on a.c=c.id "
                       "where a.asset glob ? and c.path like '%/high_map_%'",
                       ("*/Game/Model/Map/"+folder+"/Division/FinalizeScene.unity",)).fetchall()
    if not files: raise ValueError(f"FinalizeScene.unity · #{map_id}")
    asset,file,digest,c=max(files,key=lambda x:patch_revision(x[0]))
    a.checked_bundle(file,digest)
    return folder,asset,file,c


# Only immutable geometry is cached. Always resolve live locators, encounters and
# project edits again. The checksum covers the manifest and every mesh/texture.
CACHE_LIMIT = 384 * 1024**2


def geometry_cache(key, path, result=None):
    root = (RESOURCE_CACHE if PORTABLE else MOD / "Эксперименты" / BUILD / "Редактор Нептун") / "GeometryCache"
    name = root / (key + ".svsgeom")
    try:
        if result is None:
            with name.open("rb") as src:
                checksum = src.read(32)
                length = int.from_bytes(src.read(4), "little")
                if not 0 < length < 32 * 1024**2 or name.stat().st_size > CACHE_LIMIT:
                    return None
                header = src.read(length)
                h = hashlib.sha256(header)
                with path.open("xb") as dst:
                    try:
                        while block := src.read(1024**2):
                            h.update(block)
                            dst.write(block)
                        if h.digest() != checksum:
                            raise ValueError("geometry checksum")
                        data = json.loads(header)
                    except (OSError, ValueError):
                        dst.close()
                        path.unlink(missing_ok=True)
                        return None
            try:
                os.utime(name, None)
            except OSError:
                pass
            return data
        header = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode()
        if path.stat().st_size + len(header) + 36 > CACHE_LIMIT:
            return
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=root, delete=False) as dst:
            tmp = Path(dst.name)
            try:
                h = hashlib.sha256(header)
                dst.write(bytes(32) + len(header).to_bytes(4, "little") + header)
                with path.open("rb") as src:
                    while block := src.read(1024**2):
                        h.update(block)
                        dst.write(block)
                dst.seek(0)
                dst.write(h.digest())
                dst.close()
                tmp.replace(name)
            finally:
                dst.close()
                tmp.unlink(missing_ok=True)
        used = 0
        for item in sorted(root.glob("*.svsgeom"), key=lambda f: f.stat().st_mtime_ns, reverse=True):
            used += item.stat().st_size
            if used > CACHE_LIMIT:
                item.unlink(missing_ok=True)
    except OSError:
        # A read-only or concurrently evicted cache must not prevent opening a map.
        return None


def scene_rows(a,c,member,kind):
    transient=getattr(a,"scene_objects",{}).get((c,member))
    if transient is not None:return transient.get(kind,())
    return a.db.execute("select path_id,offset,size,name from objects where c=? and member=? and type=? order by path_id",
                        (c,member,kind))


class MemoryMember:
    def __init__(self,item,data):
        self.data=data
        self.objects=list(getattr(item,"objects",{}).values())

    def read_bytes(self):
        return self.data


def scene_member(a,c,member,output,checksum):
    """Portable builds read only the requested scene directly from its verified local bundle."""
    file=RESOURCE_CACHE/output
    if not file.resolve().is_relative_to((RESOURCE_CACHE).resolve()):raise ValueError(output)
    if file.is_file() and not getattr(a,"portable",False):
        if sha(file)!=checksum:raise ValueError(f"SHA-256 · {file}")
        return file
    relative,digest=a.db.execute("select path,sha256 from containers where id=?",(c,)).fetchone()
    item=a.open_bundle(a.checked_bundle(relative,digest))[member]
    reader=getattr(item,"reader",item)
    data=reader.view if hasattr(reader,"view") else reader.bytes
    if hashlib.sha256(data).hexdigest()!=checksum:raise ValueError(f"SHA-256 · {output}")
    if "." not in file.name:
        index=defaultdict(list)
        for pid,obj in sorted(item.objects.items()):
            ty=obj.type.name
            index[ty].append((pid,obj.byte_start,obj.byte_size,obj.peek_name() if ty=="GameObject" else None))
        if not hasattr(a,"scene_objects"):a.scene_objects={}
        a.scene_objects[c,member]=index
    return MemoryMember(item,data)


def compact_scene(a,c,relative,entries):
    """Skip allocating a UnityPy ObjectReader for every scene node.

    Shared meshes and materials still use UnityPy. Static batches require a
    local Mesh in the scene itself and keep the standard reader.
    """
    import subprocess
    from stand import MOD as install
    from UnityPy import Environment
    from UnityPy.files.BundleFile import BundleFile
    from UnityPy.streams import EndianBinaryReader
    cli=install/"svs-mod-manager.exe"
    scene=next(row for row in entries if "." not in row[1])
    member,name,_,expected=scene
    if not cli.is_file() or any(row[1]==name+".resS" for row in entries):return None
    # Process startup and IPC outweighed parsing savings in small interiors.
    size=a.db.execute("select nbytes from members where c=? and member=?",(c,member)).fetchone()[0]
    if not 16*1024**2<=size<=256*1024**2:return None

    class SceneBundle(BundleFile):
        def read_files(self,reader,nodes):
            for node in nodes:
                if node.path!=name:
                    super().read_files(reader,[node])
                else:
                    reader.Position=node.offset
                    self.files[name]=EndianBinaryReader(reader.read(node.size))

    path=a.game/relative
    if path not in a.verified:return None
    env=Environment()
    with path.open("rb") as stream:
        bundle=SceneBundle(EndianBinaryReader(stream),env,name=path.name)
    files=list(bundle.files.values())
    if list(bundle.files)!=[entry[1] for entry in entries]:return None
    raw=files[member].view
    if len(raw)>256*1024**2 or hashlib.sha256(raw).hexdigest()!=expected:return None
    child=subprocess.run([cli,"scene-index"],input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                         creationflags=subprocess.CREATE_NO_WINDOW,timeout=45)
    if child.returncode or not child.stdout.startswith(b"SVSI0001"):return None
    kinds={1:"GameObject",4:"Transform",23:"MeshRenderer",33:"MeshFilter",64:"MeshCollider",
           114:"MonoBehaviour",137:"SkinnedMeshRenderer",205:"LODGroup"}
    index=defaultdict(list)
    for ty,pid,start,length,off,size in struct.iter_unpack("<6I",memoryview(child.stdout)[8:]):
        label=bytes(raw[off:off+size]).decode("utf-8") if ty==1 else None
        index[kinds[ty]].append((pid,start,length,label))
    if not index["GameObject"] or len(index["GameObject"])!=len(index["Transform"]):return None
    a.bundles[path]=files
    if not hasattr(a,"scene_objects"):a.scene_objects={}
    a.scene_objects[c,member]=index
    return member,MemoryMember(None,raw)


def detail(a,map_id,path):
    import UnityPy
    folder,asset,file,c=scene_source(a,map_id)
    source={}
    entries=a.db.execute("select member,name,output,sha256 from members where c=? order by member",(c,)).fetchall()
    inputs=[(name,member,checksum) for member,name,_,checksum in entries]
    locators=semantic(a,folder,map_id)
    key=hashlib.sha256(json.dumps(["geometry-1",BUILD,asset,sorted(inputs)]).encode()).hexdigest()
    cached=geometry_cache(key,path)
    if cached is not None:
        return dict(cached,map=map_id,asset=asset,bundle=file,locators=locators)
    compact=None
    if getattr(a,"portable",False):
        import subprocess
        try:compact=compact_scene(a,c,file,entries)
        except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,struct.error,subprocess.TimeoutExpired):
            # Unsupported layout or older companion CLI. Keep the verified path.
            compact=None
    for member,name,output,checksum in entries:
        p=compact[1] if compact and member==compact[0] else scene_member(a,c,member,output,checksum)
        source[name]=(member,p)
    name=next(k for k in source if "." not in k)
    member,scene=source[name]
    shared=source[name+".sharedAssets"][1]
    resource=source.get(name+".sharedAssets.resS")
    env=shared if isinstance(shared,MemoryMember) else UnityPy.load(str(shared),*([str(resource[1])] if resource else []))
    with path.open('xb') as out:
        report=index_scene(a,c,member,scene.read_bytes(),
                           {o.path_id:o.read().m_ClassName for o in env.objects if o.type.name=="MonoScript"},out)
        meshes,materials,_,errors=resources(env,resource[1].read_bytes() if resource else b"",out)
        if report["batches"]:
            # The laboratory packs its walls, floors and ceilings into a scene-local
            # static batch. Submesh indices refer to the combined vertex buffer.
            raw=source[name+".resS"][1].read_bytes()
            local=scene if isinstance(scene,MemoryMember) else UnityPy.load(str(scene))
            combined,=[o.read() for o in local.objects if o.type.name=="Mesh"]
            points,uv,parts=mesh_arrays(combined,raw)
            for idx,tri in enumerate(parts):
                used,indices=np.unique(tri,return_inverse=True)
                v=points[used]
                offset=out.tell()
                out.write(np.column_stack((v,uv[used,:2])).astype('<f4').tobytes())
                out.write(indices.astype('<i4').tobytes())
                meshes.append(dict(id=-(idx+1),name=f"{combined.m_Name} [{idx}]",offset=offset,
                    count=len(v),indices=[tri.size],lo=v.min(0).tolist(),hi=v.max(0).tolist()))
    data=dict(report,meshes=meshes,materials=materials,errors=errors)
    if not errors:
        geometry_cache(key,path,data)
    return dict(data,map=map_id,asset=asset,bundle=file,locators=locators)

