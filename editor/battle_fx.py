"""Rebuild selected Unity particle hierarchies for SvS without donor scripts."""
from pathlib import Path
import copy
import hashlib
import re
import tempfile
from studio_bundle import UnityPy,TEMPLATE,texture,pointer,check

SEED=TEMPLATE.with_name("particle_template.bundle")
NODES={"Transform","GameObject","ParticleSystem","ParticleSystemRenderer"}
RESOURCES={"Material","Texture2D","Mesh","AssetBundle","Shader"}


def catalog(source):
    if source.game!=6:return {}
    return {Path(k).stem:k for k in sorted(source.ids,reverse=True)
            if "/HIGH/Effect/" in k and re.fullmatch(r"EF_BT_(PL|CO)_\d+_\d+\.prefab",Path(k).name)}


def clean(tree):
    if isinstance(tree,dict):
        if tree.get("m_FileID",0)!=0:tree.update(pointer(0))
        else:
            for v in tree.values():clean(v)
    elif isinstance(tree,(list,tuple)):
        for v in tree:clean(v)


def compile_effect(source,choice):
    path=catalog(source).get(choice)
    if not path:raise ValueError("Battle effect")
    env=source.open(path)
    key=source.container_key(path)
    root,=[f.container[key] for f in list(env.assets) if key in f.container]
    file=root.assetsfile
    output=UnityPy.load(SEED.read_bytes()).file
    af=next(iter(output.files.values()))
    seeds={o.type.name:o for o in af.objects.values()}
    # Standalone ParticleSystem seeds can omit the container class.
    if "AssetBundle" not in seeds:
        manifest=next(o for o in UnityPy.load(TEMPLATE.read_bytes()).objects if o.type.name=="AssetBundle")
        manifest.type_id=len(af.types)
        af.types.append(manifest.serialized_type)
        seeds["AssetBundle"]=manifest
    af.objects={o.path_id:o for o in seeds.values() if o.type.name=="Shader"}
    def emit(kind,pid,data):
        o=copy.copy(seeds[kind])
        o.assets_file=af
        o.path_id=pid
        check(pid not in af.objects,"particle ID")
        o.save_typetree(data)
        af.objects[pid]=o
    known={}
    def resource(ptr):
        if not ptr.path_id:return pointer(0)
        obj=ptr.deref()
        key=(obj.assets_file.name,obj.path_id)
        if key in known:return known[key]
        kind=obj.type.name
        pid=1000+len(known)
        check(pid<1256,"effect resource count")
        known[key]=pointer(pid)
        if kind=="Texture2D":
            tree=seeds[kind].read_typetree()
            t=obj.read()
            check(0<t.m_Width<=4096 and 0<t.m_Height<=4096,"effect texture")
            tmp=folder/(str(pid)+".png")
            t.image.save(tmp)
            texture(tree,tmp)
            tree["m_Name"]=t.m_Name
        elif kind=="Material":
            tree=seeds[kind].read_typetree()
            m=obj.read()
            tree["m_Name"]=m.m_Name
            props=tree["m_SavedProperties"]
            maps={k:v.m_Texture for k,v in m.m_SavedProperties.m_TexEnvs if v.m_Texture.path_id}
            first=next((maps[k] for k in ("_MainTex","Tex00","_BaseMap") if k in maps),next(iter(maps.values()),None))
            if first is None:
                white=seeds["Texture2D"]
                if white.path_id not in af.objects:
                    t=white.read_typetree()
                    t["image data"]=bytes([255])*len(t["image data"])
                    emit("Texture2D",white.path_id,t)
            else:props["m_TexEnvs"][0][1]["m_Texture"]=resource(first)
            if re.search("glow|hit|light|shock|fire",m.m_Name,re.I):props["m_Floats"]=[("_Dest",1.)]
            colors=dict(obj.read_typetree()["m_SavedProperties"]["m_Colors"])
            tint=next((v for k,v in colors.items() if k.startswith(("Color_","_Color","TintColor")) and v["a"]>0),None)
            if tint:props["m_Colors"]=[("_Tint",tint)]
        elif kind=="Mesh":
            tree=obj.read_typetree()
            check(not tree["m_StreamData"]["size"] and tree["m_VertexData"]["m_VertexCount"]<=65536,"effect mesh")
            clean(tree)
        else:raise ValueError(kind)
        emit(kind,pid,tree)
        return pointer(pid)
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        stack=[root]
        seen=set()
        count=0
        while stack:
            node=stack.pop()
            check(node.assetsfile==file and node.path_id not in seen and len(seen)<256,"effect tree")
            seen.add(node.path_id)
            components=[node]+[v.component for v in node.read().m_Component]
            for ref in components:
                obj=ref.deref()
                kind=obj.type.name
                check(kind in NODES and obj.assets_file==file,"Unsupported effect component "+kind)
                tree=obj.read_typetree()
                clean(tree)
                if kind=="Transform":
                    for child in ref.read().m_Children:stack.append(child.read().m_GameObject)
                elif kind=="ParticleSystemRenderer":
                    r=ref.read()
                    tree["m_Materials"]=[resource(v) for v in r.m_Materials]
                    for name in ("m_Mesh","m_Mesh1","m_Mesh2","m_Mesh3"):
                        if name in tree:tree[name]=resource(getattr(r,name))
                elif kind=="ParticleSystem":
                    count+=1
                    tree.update(looping=False,playOnAwake=True,stopAction=0)
                    mod=tree["InitialModule"]
                    mod["maxNumParticles"]=min(2048,mod["maxNumParticles"])
                    for name in ("CollisionModule","TriggerModule","LightsModule","SubModule"):
                        if name in tree:tree[name]["enabled"]=False
                emit(kind,obj.path_id,tree)
    check(0<count<=64,"particle systems")
    name=choice.lower()
    address="assets/"+name+".prefab"
    preload=[pointer(i) for i in sorted(af.objects)]
    container=[(address,dict(preloadIndex=0,preloadSize=len(preload),asset=pointer(root.path_id)))]
    meta=seeds["AssetBundle"].read_typetree()
    meta.update(m_Name=name+".bundle",m_AssetBundleName=name+".bundle",m_Container=container,m_PreloadTable=preload)
    emit("AssetBundle",1,meta)
    output.files={"CAB-"+hashlib.sha256((file.name+name).encode()).hexdigest()[:32]:af}
    data=output.save(packer="lz4")
    inspect(data,address)
    return data,address


def inspect(data,address):
    check(len(data)<=16*1024**2 and data.startswith(b"UnityFS\0"),"effect size")
    env=UnityPy.load(data)
    kinds=[o.type.name for o in env.objects]
    check(list(env.container)==[address] and not set(kinds)-NODES-RESOURCES and
          1<=kinds.count("ParticleSystem")<=64 and kinds.count("Shader")==1 and
          kinds.count("AssetBundle")==1 and all(not f.externals for f in env.assets),"effect components")
    return kinds.count("ParticleSystem")

def validate(store,meta):
    from hero_assets import asset_path,digest
    check(isinstance(meta,dict) and type(meta.get("code"))==int and
          (meta["code"]==0 or 30000<=meta["code"]<40000),"target action")
    check(type(meta.get("percent"))==int and 0<=meta["percent"]<=99,"trigger time")
    result=dict(code=meta["code"],percent=meta["percent"])
    if "sha" in meta:
        address=meta["address"]
        check(re.fullmatch("assets/ef_bt_(pl|co)_[0-9]+_[0-9]+[.]prefab",address),"effect name")
        file=asset_path(store,meta["sha"])
        check(file.stat().st_size<=16*1024**2,"effect size")
        data=file.read_bytes()
        check(digest(data)==meta["sha"],"effect SHA-256")
        inspect(data,address)
        result.update(sha=meta["sha"],address=address)
    return result


def attach(store,draft,source,options):
    from editor import atomic
    from hero_assets import asset_path,digest
    if not options or not options.get("battle"):return
    rig=draft[options["slot"]+"Rig"]
    check(rig.get("motion"),"Select an attack motion")
    meta=dict(code=int(options["battleCode"]),percent=int(options["fxTime"]))
    if options.get("effect"):
        data,address=compile_effect(source,options["effect"])
        key=digest(data)
        path=asset_path(store,key)
        from resource_pool import publish
        publish(path,data)
        meta.update(sha=key,address=address)
    rig["attack"]=validate(store,meta)
