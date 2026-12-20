"""Fit independently selected source parts in the shared right-handed preview frame."""
import numpy as np
from editor_text import tr

UNITY=(6,7,18,19)
KINDS=("costume","accessory","weapon")
ARRAYS=("vertices","normals","uv","joints","weights")


def require(ok,ru,en):
    if not ok:raise ValueError(tr(ru,en))


def nodes(view):
    return view.get("bones",view.get("names",[]))


def locate(view,name):
    names=nodes(view)
    require(name in names and "rest" in view,"Нет точки крепления "+name,"Missing attachment point "+name)
    return names.index(name)


def frame(view,idx,game):
    mat=view["rest"][idx].copy()
    if game in UNITY:mat[0]*=-1
    return mat


def anchor(view,kind,left=False):
    side="Left" if left else "Right"
    letter=side[0]
    options=(["head","Character1_Head","LOC_A01"] if kind=="accessory" else
             [letter+"_hand","Character1_"+side+"Hand","hand_"+letter,letter+"_weapon",
              "LOC_W"+letter+"01","LOC_W"+letter+"01_G"+("4" if left else "3")])
    names=nodes(view)
    return next((names.index(k) for k in options if k in names),None)


def extract(view,part):
    f=view["parts"][part]
    ids,inv=np.unique(f.reshape(-1),return_inverse=True)
    return {k:view[k][ids].copy() for k in ARRAYS},inv.reshape(f.shape).astype("<i4")


def fit_piece(piece,source,source_game,target,target_game,kind):
    src,dst=nodes(source),nodes(target)
    require(src and dst and "rest" in source and "rest" in target,
            "Для примерки нужен совместимый скелет.","Fitting requires a compatible skeleton.")
    if kind=="costume":
        joints=piece["joints"]
        # Victory includes a duplicated UV seam with signed coefficients.
        # Its negative influence still references a real joint.
        valid=piece["weights"]!=0
        mapping=np.zeros(len(src),dtype=np.uint16)
        # The garment already includes its own skirt and shoe offsets. Keep
        # those instead of collapsing their rest geometry to the target hem.
        for key in (("Character1_Neck","Character1_Hips","Character1_LeftHand","Character1_RightHand")
                    if source_game in UNITY else ("neck","root","L_hand","R_hand")):
            a,b=frame(source,locate(source,key),source_game),frame(target,locate(target,key),target_game)
            require(np.linalg.norm(a[:3,3]-b[:3,3])<.025,"Несовместимая поза костюма.","Incompatible outfit pose.")
        for i in np.unique(joints[valid]):
            j=int(i)
            # Extra cloth joints may be absent, for example a second skirt.
            # Only fall back along the original parent chain for those joints.
            if src[j] not in dst and any(x in src[j].lower() for x in ("skirt","himo","ribbon","cloth")):
                while j>=0 and src[j] not in dst:j=source["parents"][j]
            require(j>=0,"Нет крепления ткани.","Missing cloth anchor.")
            mapping[i]=locate(target,src[j])
        joints[~valid]=0
        piece["joints"]=mapping[joints]
        return
    used=np.unique(piece["joints"][piece["weights"]>0])
    require(len(used)==1,"У детали несколько креплений.","The part uses multiple bones.")
    socket=src[used[0]]
    if source_game in (15,16,17) and socket in ("L_weapon","R_weapon"):
        parent=source["parents"][used[0]]
        if parent>=0 and src[parent] in ("L_hand","R_hand"):
            socket=src[parent]
    left=socket.startswith(("L_","LOC_WL","hand_L")) or "Left" in socket
    a,b=anchor(source,kind,left),anchor(target,kind,left)
    require(None not in (a,b),"Отсутствует совместимая точка крепления.","No compatible attachment point.")
    # The donor has already posed the item in world space. Keep the donor's
    # orientation, even when two engines use different local joint axes.
    piece["vertices"]+=frame(target,b,target_game)[:3,3]-frame(source,a,source_game)[:3,3]
    piece["joints"]=np.zeros_like(piece["joints"],dtype=np.uint16)
    piece["joints"][:,0]=b
    piece["weights"][:]=0
    piece["weights"][:,0]=1


def matches(k,kind):
    if kind=="costume":return k=="body" or k.startswith("body_cut")
    return k.startswith("donor_"+kind+"_")


def replace(target,images,game,source,textures,other,kind):
    old=[k for k in target["parts"] if matches(k,kind)]
    new=[k for k in source["parts"] if matches(k,kind)]
    require(new and (old or kind!="costume"),"Не найдена отдельная деталь для примерки.","No separate part available for fitting.")
    if kind=="costume":
        require((other in UNITY)==(game in UNITY),"Костюму нужен скелет того же семейства.","An outfit requires the same rig family.")
    prepared=[]
    for k in new:
        piece,faces=extract(source,k)
        fit_piece(piece,source,other,target,game,kind)
        dtype=target["joints"].dtype
        require(piece["joints"].max()<=np.iinfo(dtype).max,"Слишком много костей.","Too many bones.")
        piece["joints"]=piece["joints"].astype(dtype)
        prepared.append((k,piece,faces,textures[k+"_c"]))
    for key in old:
        del target["parts"][key]
        # The replacement can come from a different game and archive.
        target.get("sourceMaps",{}).pop(key,None)
        target.get("partLabels",{}).pop(key,None)
        images.pop(key+"_c",None)
    for k,piece,faces,image in prepared:
        start=len(target["vertices"])
        target["parts"][k]=faces+start
        if kind!="costume" and game in (1,2,3,4,5,15,16,17):
            target.setdefault("rigidAttachments",[]).append(
                (start,start+len(piece["vertices"]),int(piece["joints"][0,0])))
        if k in source.get("partLabels",{}):
            target.setdefault("partLabels",{})[k]=source["partLabels"][k]
        images[k+"_c"]=image
        for key in ARRAYS:target[key]=np.concatenate((target[key],piece[key]))
    # Drop unused vertices, retaining shared faces and their original weights.
    used=np.unique(np.concatenate([f.reshape(-1) for f in target["parts"].values()]))
    lookup=np.zeros(len(target["vertices"]),dtype="<i4")
    lookup[used]=np.arange(len(used))
    if "rigidAttachments" in target:
        # Removed slots leave no vertices. Surviving ranges can shift when
        # a body is replaced before the next attachment in this recipe.
        ranges=[]
        for start,end,bone in target["rigidAttachments"]:
            a,b=np.searchsorted(used,[start,end])
            if a<b:ranges.append((int(a),int(b),bone))
        target["rigidAttachments"]=ranges
    for k,faces in target["parts"].items():target["parts"][k]=lookup[faces]
    for key in ARRAYS:target[key]=target[key][used]
    if "signedWeightVertices" in target or "signedWeightVertices" in source:
        signed=np.flatnonzero((target["weights"]<0).any(axis=1)).tolist()
        if signed:target["signedWeightVertices"]=signed
        else:target.pop("signedWeightVertices",None)


def apply(game,view,images,items,tools):
    from rebirth_build import open_donor
    from donor_sets import assemble,catalogue
    require(isinstance(items,list) and 1<=len(items)<=len(KINDS),"Неверный комплект.","Invalid outfit.")
    loaded={}
    labels=[]
    seen=set()
    # Normalize order so repinning the same parts reuses the same asset.
    for item in sorted(items,key=lambda i:KINDS.index(i["kind"])):
        n,folder,kind=item["game"],item["folder"],item["kind"]
        require(type(n)==int and (1<=n<=19 or n==21) and kind in KINDS and kind not in seen,
                "Недопустимый источник или повтор детали.","Invalid source or duplicate slot.")
        seen.add(kind)
        if (n,folder) not in loaded:
            source=open_donor(dict(game=n,folder=folder),tools)
            loaded[n,folder]=source,catalogue(source)
        source,links=loaded[n,folder]
        link=next((x for x in links if x["player"]==item["player"] and x["slot"]==item["slot"]
                   and x["kind"]==item["role"] and x["path"]==item["path"] and x["id"]==item["id"]),None)
        require(link and (link["kind"]==kind or (kind=="costume" and link["kind"]=="body" and link["id"]>0)),
                "Выбранная деталь не найдена в каталоге.","Selected part not found in the catalog.")
        options={"slot":link["slot"]}
        if (n<=7 or n==21 or n in (15,16,17) and link["slot"]=="normal") and link["id"]:
            options[kind]=link["id"]
        mesh,tex,_=assemble(source,link["player"],link["slot"],options,link["path"])
        replace(view,images,game,mesh,tex,n,kind)
        labels.append(item["title"])
    return labels


def recipe(data,forms):
    """Portable receipt. Never serialize donor install directories, even on resave."""
    slot=data["slot"]
    if slot not in ("normal","hdd","next") or (forms.get(slot+"Rig") or {}).get("sha")!=data["sha"]:
        raise ValueError("Outfit / model SHA-256")
    def origin(item):
        game=item["game"]
        if type(game)!=int or not (1<=game<=19 or game==21):raise ValueError("Outfit source")
        result=dict(game=game)
        for key in ("slot","player","path"):
            value=item[key]
            if not isinstance(value,str) or not value or len(value)>1024 or ":" in value or value.startswith(("/","\\")) or ".." in value.replace("\\","/").split("/"):
                raise ValueError("Outfit "+key)
            result[key]=value
        return result
    result=origin(data)
    items=[]
    for item in data["items"]:
        if item["kind"] not in KINDS or any(i["kind"]==item["kind"] for i in items) or item["role"] not in (*KINDS,"body"):
            raise ValueError("Outfit slot")
        items.append(dict(origin(item),kind=item["kind"],role=item["role"],id=int(item["id"]),title=str(item["title"])[:256]))
    if not items:raise ValueError("Empty outfit")
    return dict(result,items=sorted(items,key=lambda i:KINDS.index(i["kind"])),sha=data["sha"])
