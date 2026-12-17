"""Game Maker R:Evolution · resolve DbItem and DbAttach against local Addressables."""
from pathlib import PurePosixPath
from game_maker import HIGH,check
import numpy as np


def data(source,path):
    key=source.container_key(path)
    obj,=[r for k,r in source.open(path).container.items() if k==key and r.type.name=="MonoBehaviour"]
    return obj.read_typetree()["datas_"]


def catalog(source):
    base="Assets/AppData/Resource/Quality/HIGH/"
    def db(key):
        path="Database/Data/Object/"+key+".asset"
        return data(source,(HIGH if HIGH+path in source.ids else base)+path)
    names="Assets/AppData/Localized/MULTI/Resource/Quality/HIGH/Database/Data/Object/StrDatabase.asset"
    labels={r["id_"]:r["en_text_"] or r["jp_text_"] for r in data(source,names)} if names in source.ids else {}
    lookup={r["id_"]:r for r in db("DbAttach")}
    models={PurePosixPath(k).stem:k for root in (base,HIGH) for k in source.ids
            if k.startswith((root+"Model/Attach/",root+"Model/Chara/")) and k.endswith(".prefab")}
    def paths(code,color):
        if code not in lookup:return []
        obj=lookup[code]
        prefix="A" if obj["category_"] else "W"
        parts=[]
        for part in obj["parts_"]:
            n=part["model_"]
            if not n:continue
            socket=part["locate_"]
            mount={10:"LOC_WR01",12:"LOC_WL01"}.get(socket)
            if 14<=socket<=28:mount=f"LOC_A{socket-13:02}"
            key=f"{prefix}{n:04}_{color:03}"
            if not mount or key not in models or part["use_effect_"]:return []
            parts.append(dict(mesh=models[key],socket=mount))
        return parts
    result=[]
    for row in db("DbItem"):
        kind={1:"weapon",3:"costume",4:"accessory"}.get(row["category_"])
        if not kind:continue
        owner,code,color,extra,variant=row["custom_"][:5]
        if kind=="costume":
            path=models.get(f"C{code:04}_{color:03}")
            if not path:continue
            parts=paths(extra,variant)
        else:
            parts=paths(code,color)
            if not parts:continue
            path=parts[0]["mesh"]
        name=labels.get(row["name_id_"]) or PurePosixPath(path).stem
        result.append(dict(id=row["id_"],kind=kind,owner=owner,name=name.strip(),mesh=path,parts=parts,code=code,color=color))
    return result


def choices(source,rows):
    items=catalog(source)
    for row in rows:
        row["gear"]={kind:[dict(id=v["id"],name=v["name"],mesh=v["mesh"]) for v in items
                    if v["kind"]==kind and v["owner"] in (0,int(row["id"]))]
                    for kind in ("weapon","costume","accessory")}
    return rows


def select(source,profile,options,items=None):
    if not options or not any(options.get(k) for k in ("weapon","accessory","costume")):return
    check(options.get("slot")=="normal","Equipment requires base form")
    if items is None:items=catalog(source)
    form=profile["forms"]["normal"]
    parts={}
    for kind in ("costume","accessory","weapon"):
        if not options.get(kind):continue
        valid=[v for v in items if v["kind"]==kind and v["id"]==int(options[kind]) and v["owner"] in (0,profile["playerId"])]
        check(len(valid)==1,"Incompatible "+kind)
        item=valid[0]
        if kind=="costume":
            form.update(mesh=item["mesh"],textureSet=item["color"],itemId=item["id"],modelId=item["code"])
            if item["parts"]:parts["accessory"]=item
        else:parts[kind]=item
    form["wearables"]=parts


def equip(source,form,view,images):
    from model_preview import MeshHandler,local_matrix
    for kind,item in form["wearables"].items():
        index=0
        def visit(go,matrix):
            nonlocal index
            if not go.m_IsActive:return
            components={c.component.type.name:c.component for c in go.m_Component}
            node=components["Transform"].read()
            world=matrix@local_matrix(node)
            # Switch hair accessories may use a skinned renderer. Keep its bind
            # geometry in local space for this static preview only.
            renderer="SkinnedMeshRenderer" if "prefab" in part and "SkinnedMeshRenderer" in components else "MeshRenderer"
            if renderer in components and components[renderer].read().m_Enabled:
                r=components[renderer].read()
                mesh=(r if renderer=="SkinnedMeshRenderer" else components["MeshFilter"].read()).m_Mesh.read()
                handler=MeshHandler(mesh)
                handler.process()
                p,n,uv=map(np.asarray,(handler.m_Vertices,handler.m_Normals,handler.m_UV0))
                if n.shape==(len(p),4):n=n[:,:3]
                check(p.shape==n.shape==(len(p),3) and uv.shape==(len(p),2) and
                      0<len(p)<=100000 and all(np.isfinite(v).all() for v in (p,n,uv,world)),"wearable geometry")
                base=len(view["vertices"])
                vertices=p@world[:3,:3].T+world[:3,3]
                normals=n@np.linalg.inv(world[:3,:3])
                normals/=np.maximum(np.linalg.norm(normals,axis=1,keepdims=True),1.e-10)
                ids=np.zeros((len(p),4),dtype=np.uint16)
                ids[:,0]=bone
                weights=np.zeros_like(ids,dtype=float)
                weights[:,0]=1.
                for k,v in zip(("vertices","normals","uv","joints","weights"),(vertices,normals,uv,ids,weights)):
                    view[k]=np.concatenate((view[k],v))
                for ref,tri in zip(r.m_Materials,handler.get_triangles(),strict=True):
                    m=ref.read()
                    prop=dict(m.m_SavedProperties.m_TexEnvs)
                    unlimited=getattr(source,"game",0)==19
                    im=prop["_BaseMap" if unlimited else "_MainTex"].m_Texture.read().image.convert("RGBA")
                    if unlimited:
                        from unlimited_switch import palette
                        tint=prop.get("_ColoringMask")
                        if tint and tint.m_Texture.path_id:
                            palette(im,tint.m_Texture.read().image,dict(m.m_SavedProperties.m_Colors))
                        im.putalpha(255)
                    mask=prop.get("_TransparencyMask" if unlimited else "_ClippingMask")
                    if mask and mask.m_Texture.path_id:
                        im.putalpha(mask.m_Texture.read().image.getchannel("R").resize(im.size))
                    side="left_" if kind=="weapon" and part["socket"]=="LOC_WL01" else ""
                    key=f"donor_{kind}_{side}{index}"
                    index+=1
                    faces=np.asarray(tri,dtype="i4")
                    check(faces.ndim==2 and faces.shape[1]==3 and faces.min()>=0 and faces.max()<len(p),"wearable triangles")
                    view["parts"][key]=faces+base
                    images[key+"_c"]=im
            for child in node.m_Children:visit(child.read().m_GameObject.read(),world)
        for part in item["parts"]:
            if "prefab" in part:
                from switch_gear import prefab
                key=part["prefab"]
                obj=prefab(source,part)
            else:
                key=source.container_key(part["mesh"])
                obj,=[v for k,v in source.open(part["mesh"]).container.items() if k==key and v.type.name=="GameObject"]
            bone=view["names"].index(part["socket"])
            before=index
            visit(obj.read(),view["rest"][bone])
            check(index>before,"No rigid model "+key)
    form.update(vertices=len(view["vertices"]),textures={k:list(v.size) for k,v in images.items()})
