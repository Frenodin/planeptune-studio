"""Adapt Unity 2021.3/2022.3 skinned meshes to the SvS 2021.2 hero builder."""
from model_preview import MeshHandler, np, local_matrix
from game_maker import check
from rebirth_rig import MAP

CORE = {"Character1_"+name for name in MAP.values()}
SOCKETS = ("LOC_WL01","LOC_WR01")


def weights(indices, values, mapping, count):
    joints = np.asarray(indices)
    check(joints.ndim==2 and joints.shape[0]==count and 1<=joints.shape[1]<=4, "influences")
    if values is None:
        check(joints.shape[1]==1,"missing weights")
        w = np.ones(joints.shape)
    else:
        w = np.asarray(values)
    check(w.shape==joints.shape and np.isfinite(w).all() and w.min()>=0,"weights")
    check(joints.min()>=0 and joints.max()<len(mapping) and min(mapping)>=0 and max(mapping)<512,"joint index")
    total = w.sum(axis=1,keepdims=True)
    check(np.allclose(total,1,atol=.0005),"weight sum")
    pad = ((0,0),(0,4-joints.shape[1]))
    return np.pad(np.array(mapping,dtype="u1" if max(mapping)<256 else "<u2")[joints],pad),np.pad(w/total,pad)


def geometry(source, form):
    env = source.open(form["mesh"])
    prefab, = (r for name,r in env.container.items() if name==source.container_key(form["mesh"]) and r.type.name=="GameObject")
    form["prefabPathId"] = prefab.path_id
    nodes = {}
    skins = []
    def walk(obj,parent,world):
        t, = (c.component.read() for c in obj.m_Component if c.component.type.name=="Transform")
        node = t.m_GameObject.read().m_Name
        matrix = world@local_matrix(t)
        key = t.m_GameObject.path_id
        check(key not in nodes,"duplicate node")
        nodes[key] = (node,parent,matrix)
        for c in obj.m_Component:
            if c.component.type.name=="SkinnedMeshRenderer":
                skin = c.component.read()
                if skin.m_Enabled:
                    skins.append(skin)
        for ch in t.m_Children:
            walk(ch.read().m_GameObject.read(),key,matrix)
    walk(prefab.read(),None,np.eye(4))
    check(skins,"empty prefab")
    needed = set()
    def use(key):
        while key is not None and key not in needed:
            needed.add(key)
            key = nodes[key][1]
    mounts={part["socket"] for item in form.get("wearables",{}).values() for part in item["parts"]}
    check(mounts<={n for n,_,_ in nodes.values()},"gear socket")
    for k,(n,_,_) in nodes.items():
        # Vert (SvS Switch) duplicates attachment points below *_G effect nodes.
        parent=nodes[k][1]
        effect_copy=n in mounts and parent in nodes and nodes[parent][0]==n+"_G"
        if n in CORE or n in SOCKETS or (n in mounts and not effect_copy):
            use(k)
    refs = []
    for r in skins:
        bones = [p.read().m_GameObject.path_id for p in r.m_Bones]
        for k in bones:
            use(k)
        refs.append(bones)
    keys = [k for k in nodes if k in needed]
    lookup = {k:i for i,k in enumerate(keys)}
    names = [nodes[k][0] for k in keys]
    required=CORE.union(SOCKETS)
    if getattr(source,"game",0)==19:
        if form["modelId"]==190:required={k for k in required if not k.startswith("Character1_RightHand") or k=="Character1_RightHand"}
        if form["modelId"]==300:required.discard("LOC_WL01")
    check(len(set(names))==len(keys)<=512 and required<=set(names),"skeleton")
    rest = np.stack([nodes[k][2] for k in keys])
    check(np.isfinite(rest).all() and np.allclose(np.linalg.det(rest),1,atol=.002),"rest pose")
    parts,images,records = {},{},[]
    variants = {}
    arrays = []
    offset = 0
    worst = 0.
    for r,bones in zip(skins,refs):
        mesh = r.m_Mesh.read()
        check(len(mesh.m_BindPose)==len(bones),"bind poses")
        corrections=[]
        for b,k in zip(mesh.m_BindPose,bones):
            inv = np.array([[getattr(b,f"e{i}{j}") for j in range(4)] for i in range(4)])
            check(np.isfinite(inv).all(),"bind matrix")
            delta=nodes[k][2]@inv
            check(np.allclose(delta[3],[0,0,0,1]) and np.isfinite(delta).all() and
                  .1<np.linalg.det(delta[:3,:3])<10,"bind matrix")
            corrections.append(delta)
            worst=max(worst,float(np.max(np.abs(delta-np.eye(4)))))
        h = MeshHandler(mesh)
        h.process()
        p,n,uv = map(np.asarray,(h.m_Vertices,h.m_Normals,h.m_UV0))
        check(p.shape==n.shape==(len(p),3) and uv.shape==(len(p),2) and
              all(np.isfinite(x).all() for x in (p,n,uv)),"vertex data")
        j,w = weights(h.m_BoneIndices,h.m_BoneWeights,[lookup[k] for k in bones],len(p))
        # Unity evaluates each renderer against its own inverse bind poses.
        # Bake that deformation before merging renderers into one rest skeleton.
        if not np.allclose(corrections,np.eye(4),atol=.001):
            by_joint={lookup[k]:m for k,m in zip(bones,corrections)}
            transforms=np.stack([by_joint.get(i,np.eye(4)) for i in range(len(keys))])
            blend=sum(w[:,i,None,None]*transforms[j[:,i]] for i in range(w.shape[1]))
            p=np.einsum("nij,nj->ni",blend[:,:3,:3],p)+blend[:,:3,3]
            n=np.einsum("nij,nj->ni",blend[:,:3,:3],n)
            n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1.e-10)
        arrays.append((p,n,uv,j,w))
        sub = list(h.get_triangles())
        check(len(sub)==len(r.m_Materials),mesh.m_Name+" materials")
        record = dict(mesh=mesh.m_Name,pathId=r.m_Mesh.path_id,vertices=len(p),materials=[])
        for ref,tri in zip(r.m_Materials,sub):
            m = ref.read()
            tex = dict(m.m_SavedProperties.m_TexEnvs)
            ptr = (tex.get("_BaseMap") if getattr(source,"game",0)==19 else tex["_MainTex"]).m_Texture
            image = ptr.read()
            name = image.m_Name.removeprefix("001_").removesuffix("_c")
            if name not in ("face","face_parts","body","hair"):
                name="texture_"+str(ptr.path_id).replace("-","n")
            mask = tex.get("_TransparencyMask" if getattr(source,"game",0)==19 else "_ClippingMask")
            cut = mask is not None and mask.m_Texture.path_id!=0
            tint=tex.get("_ColoringMask") if getattr(source,"game",0)==19 else None
            if tint is not None and tint.m_Texture.path_id:
                name+="_palette_"+str(ref.path_id).replace("-","n")
            else:tint=None
            if cut:
                name += "_cut"
            # Similar material names can refer to distinct masks or base textures.
            signature=(ptr.path_id, mask.m_Texture.path_id if cut else 0, ref.path_id if tint else 0)
            choices=variants.setdefault(name,{})
            if signature not in choices:
                choices[signature]=name if not choices else f"{name}_v{len(choices)+1}"
            name=choices[signature]
            record["materials"].append(dict(slot=name,name=m.m_Name,pathId=ref.path_id,texture=image.m_Name,textureId=ptr.path_id,
                                             maskId=mask.m_Texture.path_id if cut else None))
            if name+"_c" not in images:
                pixels = image.image.convert("RGBA")
                if getattr(source,"game",0)==19:
                    # BaseMap alpha is a shader channel, transparency has a separate mask.
                    if tint:
                        from unlimited_switch import palette
                        colors=dict(m.m_SavedProperties.m_Colors)
                        palette(pixels,tint.m_Texture.read().image,colors)
                    pixels.putalpha(255)
                if cut:
                    alpha = mask.m_Texture.read().image.getchannel("R")
                    pixels.putalpha(alpha.resize(pixels.size))
                if getattr(source,"game",0)==19 and not cut:check(pixels.getextrema()[3]==(255,255),"invisible base")
                images[name+"_c"] = pixels
            idx = np.array(tri,dtype="i4")
            check(idx.ndim==2 and idx.shape[1]==3 and idx.min()>=0 and idx.max()<len(p),"triangles")
            parts.setdefault(name,[]).append(idx+offset)
        records.append(record)
        offset += len(p)
    form.update(renderers=records,vertices=offset,bindError=worst,
                textures={k:list(v.size) for k,v in images.items()})
    return dict(zip(("vertices","normals","uv","joints","weights"),
                    (np.concatenate(x) for x in zip(*arrays))),
                parts={k:np.concatenate(v) for k,v in parts.items()},rest=rest,names=names,
                parents=[lookup.get(nodes[k][1],-1) for k in keys]),images


def preview(view):
    # The editor viewport is right-handed and uses top-left UVs.
    for key in ("vertices","normals"):
        view[key] = view[key].astype("<f4")
        view[key][:,0] *= -1
    view["uv"] = view["uv"].astype("<f4")
    view["uv"][:,1] = 1-view["uv"][:,1]
    view["parts"] = {k:v[:,::-1].astype("<i4") for k,v in view["parts"].items()}
    return view


def animation_axes(names,rest,target):
    """Match the basis for world rotations copied by HeroSkins.Pose.

    Preserve donor pivots, geometry and the world frames of unmapped children.
    The bundle writer derives both new local frames and inverse binds from this rest.
    """
    aligned=rest.copy()
    for i,name in enumerate(names):
        if name.startswith("Character1_") and name in target:
            aligned[i,:3,:3]=target[name][1][:3,:3]
    check(np.isfinite(aligned).all() and np.allclose(np.linalg.det(aligned),1,atol=.002),"animation axes")
    return aligned


def convert(view,target):
    # Native Unity positions and SvS animation axes. Keep garment and hair chains under the animated joints.
    names=view["names"]
    rest=animation_axes(names,view["rest"],target)
    bones = []
    mapped = []
    for name,parent,matrix in zip(names,view["parents"],rest):
        if name in CORE or name in SOCKETS:
            check(name in target,name)
        if name.startswith("Character1_"):
            if name in target:
                mapped.append(name)
            else:
                name = "GMR_"+name
        local = matrix if parent<0 else np.linalg.inv(rest[parent])@matrix
        bones.append(dict(name=name,parent=parent,local=local.ravel().tolist()))
    spec = dict(bones=bones,boneCount=len(bones),vertexCount=len(view["vertices"]),parts=[])
    if len(bones)>256:spec["jointBytes"]=2
    chunks = [view[k].astype(("<u2" if len(bones)>256 else "u1") if k=="joints" else "<f4").tobytes()
              for k in ("vertices","normals","uv","joints","weights")]
    for name,f in view["parts"].items():
        spec["parts"].append(dict(name=name,count=int(f.size)))
        chunks.append(f.astype("<i4").tobytes())
    return spec,b"".join(chunks),dict(mapping=mapped,coreJoints=len(CORE),
        height=float(np.ptp(view["vertices"][:,1])),bones=len(bones))

