"""Resolve native motion references and sample Tamsoft skins in their bind spaces."""
import base64
from dataclasses import dataclass
import re
import struct
import numpy as np
from action_u import words
from donor_legacy_model import check,_records
from donor_legacy_motion import _cat_names,_select,PACKAGES


@dataclass(frozen=True)
class Rig:
    archive:str
    name:str
    index:int
    ids:tuple


@dataclass(frozen=True)
class Part:
    rig:Rig
    attach:bool=False
    socket:int|None=None


def _catalog(source):
    if not hasattr(source,"_legacy_tmd_names"):
        files={}
        for i,(arc,key,n,p) in _records(source).items():
            if source.game==10:
                if not (key.lower().endswith(".tmd2") or "_mdl.cat/1#" in key.lower()):continue
            elif not key.partition("#")[0].lower().endswith((".cat/data",".tmd0")):continue
            files.setdefault(arc.lower(),[]).append((arc,key,i,p,n))
        source._legacy_tmd_names=files
        source._legacy_tmd_rigs={}
    return source._legacy_tmd_names


def _rigs(source,archive):
    key=archive.lower()
    files=_catalog(source)
    cache=source._legacy_tmd_rigs
    if key not in cache:
        result=[]
        choices=files.get(key)
        if choices:
            with source.path(choices[0][0]).open("rb") as f:
                for arc,name,i,offset,n in choices:
                    if n<160:continue
                    f.seek(offset)
                    head=f.read(min(n,208))
                    if head[:4]!=b"tmd0":continue
                    if source.game==10:
                        if len(head)<208 or words(head,40)[0]!=208:continue
                        table,=words(head,172)
                        count,=words(head,184)
                    else:
                        table,count=words(head,140,2)
                    if not count:continue
                    check(count<=512 and table+count*24<=n,"TMD joint table")
                    f.seek(offset+table)
                    labels=f.read(24*count)
                    check(len(labels)==24*count,"TMD joints")
                    ids=tuple(int(x) for x in np.frombuffer(labels,"<u4")[::6])
                    result.append(Rig(arc,name,i,ids))
        cache[key]=result
    return cache[key]


def _pick(rigs,ids,*,exact=False):
    """Only fall back across folders for a complete match, never a shared root."""
    target=set(ids)
    best=score=None
    for rig in rigs:
        if ids==rig.ids:return rig
        if exact:continue
        joint_ids=set(rig.ids)
        same=len(joint_ids&target)
        if not same or (same!=len(target) and same!=len(joint_ids) and
                        same<max(2,min(len(joint_ids),len(target))*.5)):continue
        fit=(same,-abs(len(ids)-len(rig.ids)))
        if score is None or fit>score:best,score=rig,fit
    return best


def _actor(source,code,body=None):
    if not hasattr(source,"_legacy_cat_forms"):
        from donor_people import cat_players
        source._legacy_cat_forms={spec["modelId"]:spec for row in cat_players(source)
                                  for spec in row["forms"].values()}
    spec=source._legacy_cat_forms.get(code)
    if not spec:return []
    sections=[Part(q) for q in _rigs(source,spec["mesh"])]
    if not sections:return []
    if source.game==9 and body is not None and "Cos02_00" in spec["mesh"]:
        # The catalogue portrait uses Cos02. Most body takes instead contain
        # Cos00's longer skirt and accessory chains, in the same character set.
        original=sections[0].rig
        variants=_rigs(source,spec["mesh"].replace("Cos02_00","Cos00_00"))
        match=_pick([original,*variants],body.ids)
        if match and len(set(match.ids)&set(body.ids))>len(set(original.ids)&set(body.ids)):
            sections[0]=Part(match)
    if not (source.game==8 and code in ("g08","g09")):
        sections.extend(Part(q,True) for q in _rigs(source,spec["head"]))
    if "processor" in spec:sections.extend(Part(q) for q in _rigs(source,spec["processor"]))
    return sections


def _cat_take(source,arc,title):
    if not hasattr(source,"_legacy_cat_motions"):
        source._legacy_cat_motions={(a,k):i for i,(a,k,_,_) in _records(source).items() if ".cat/2#" in k}
    for (kind,no),label in _cat_names(source,arc).items():
        if kind!=2 or label!=title:continue
        path=f"{arc}/2#{no}"
        row=source._legacy_cat_motions.get((arc,path))
        if row is not None:return _select(source,arc,path,row,None)[0]


def _weapon_socket(body,weapon,actor,prop):
    """A keyed body prefix is the authoritative socket for the trailing weapon."""
    if not body or not weapon or not actor or not prop or body.last!=weapon.last:return
    count=len(weapon.ids)-len(prop.ids)
    if count<2 or weapon.ids[count:]!=prop.ids:return
    for i,ident in enumerate(weapon.ids[:count]):
        if ident not in actor.ids or ident not in body.ids:return
        if not np.allclose(body.pose(body.ids.index(ident)),weapon.pose(i),atol=.0002):return
    return weapon.ids[count-1]


def _older(source,arc,clip,title):
    if match:=re.fullmatch(r"motion/([ng]\d\d)_mot\.cat",arc):
        code=match[1]
        if source.game==9 and code=="g10":
            # The same wrist chain occurs in 16 body and weapon takes.
            stem=re.sub(r"_(?:hr|wp00)$","",title)
            body=clip if title==stem else _cat_take(source,arc,stem)
            prop=clip if title.endswith("_wp00") else _cat_take(source,arc,stem+"_wp00")
            group=_actor(source,code,body)
            if group and prop is not None and prop.last==clip.last:
                for weapon in _rigs(source,"chara/10/g10Wep00_00.cat"):
                    socket=_weapon_socket(body,prop,group[0].rig,weapon)
                    if socket is not None:return [*group,Part(weapon,socket=socket)]
        if source.game==9 and "_wp" in title:
            # The two weapon CATs on character 13 are shared by both forms.
            folder="chara/"+code[1:]+"/"
            keys=[key for key in _catalog(source) if key.startswith(folder) and
                  key.endswith(("wep00_00.cat","main.cat"))]
            target=_pick([q for k in keys for q in _rigs(source,k)],clip.ids)
            return [Part(target)] if target else []
        if source.game==8 and code in ("g08","g09") and title.endswith("_hr"):
            # Both transformed reporters have a placeholder head triangle.
            # The hair track uses the same n08/n09 rig as their human form.
            code="n"+code[1:]
        body=clip
        if source.game==9 and code.startswith("n") and title.endswith("_hr"):
            body=_cat_take(source,arc,title[:-3])
        return _actor(source,code,body)
    if match:=re.fullmatch(r"(enemy\d+/en\d+)(_\d+)?_mot\.cat",arc):
        root=match[1]
        suffix=match[2] or "_00"
        keys=[root+suffix+".cat"]
        keys.extend(k for k in _catalog(source) if k.startswith(root+"_") and k!=keys[0])
        pools=[_rigs(source,k) for k in keys]
        target=_pick([q for group in pools for q in group],clip.ids)
        if not target and (alias:=re.match(r"(en\d+)_",title)):
            # U reuses en27 under en28_mot and en29_mot with no local model.
            key=arc.split("/")[0]+"/"+alias[1]+"_00.cat"
            target=_pick(_rigs(source,key),clip.ids,exact=True)
            return [Part(target)] if target else []
        if not target and title.endswith("_hr"):
            target=next((pool[1] for pool in pools if len(pool)>=3 and
                         165002967 in pool[2].ids and set(clip.ids).intersection(pool[1].ids)),None)
        if not target:return []
        pool=next(group for group in pools if target in group)
        # MegaTagmension's hero opponents keep head, hair and body in one CAT.
        if len(pool)>=3 and 165002967 in pool[2].ids and pool[0].ids==(2693855592,):
            return [Part(pool[2]),Part(pool[0],True),Part(pool[1],True)]
        return [Part(target)]
    pool=_rigs(source,arc)
    names=_cat_names(source,arc)
    def score(rig):
        name=names.get((0,int(rig.name.rsplit("#",1)[1])),"")
        return len(name) if name and title.startswith(name) else 0
    target=_pick(sorted(pool,key=score,reverse=True),clip.ids)
    return [Part(target)] if target else []


def _ninja_tuple(source,prefix,mini=False):
    get=lambda suffix:_rigs(source,"mdl/tmd/"+prefix+suffix+".tmd2")
    body=(get("_cos01_00") if mini else []) or get("_cos00_00")
    if body:
        return [Part(body[0]),*[Part(q,True) for q in get("_face00_00")+get("_hair00_00")]]
    return [Part(q) for q in get("_00")]


def _ninja(source,arc,name,clip,title):
    catalog=_catalog(source)
    if arc.endswith("_mot.cat"):
        pool=_rigs(source,arc[:-8]+"_mdl.cat")
        at=int(name.rsplit("#",1)[1])-1
        if 0<=at<len(pool) and set(clip.ids)<=set(pool[at].ids):return [Part(pool[at])]
        target=_pick(pool,clip.ids)
        return [Part(target)] if target else []
    if arc.startswith("mdl/tmo/"):
        return [Part(r) for r in _rigs(source,arc.replace("/tmo/","/tmd/")[:-5]+".tmd2")]
    if match:=re.search(r"m2_cha\d+",title):
        stems=[prefix+"mdl/tmd/"+match[0] for prefix in ("adv/","")]
        if arc.endswith(PACKAGES):stems.reverse()
        if "mouth" in title or "mouse" in title:
            pool=[q for stem in stems for key in ("_mouth","_mouse")
                  for q in _rigs(source,stem+key+".tmd2")]
        else:pool=[q for stem in stems for q in _rigs(source,stem+".tmd2")]
        target=_pick(pool,clip.ids)
        return [Part(target)] if target else []
    actor=re.search(r"(?:pl|en)\d{3}",title)
    prefix=actor[0] if actor else None
    if not prefix:
        number=re.search(r"/act(\d{3})\.tactpkg$",arc)
        if number:
            idx=int(number[1])
            prefix=f"pl{idx:03}" if idx<10 else f"en{idx-11:03}"
    weapon="_wp" in title or "_weapon" in title
    if prefix and not weapon:
        parts=_ninja_tuple(source,prefix,arc=="mot/minigame.tactpkg")
        if _pick([q.rig for q in parts],clip.ids):return parts
    if prefix and weapon:
        pool=[q for key in catalog if key.startswith("mdl/tmd/"+prefix+"_") and "weapon" in key
              for q in _rigs(source,key)]
        if title.endswith(("_l","_r")):
            pool.sort(key=lambda q:not q.name.lower().endswith(title[-2:]+".tmd2"))
        target=_pick(pool,clip.ids,exact=True)
        if target:return [Part(target)]
        # A weapon take can include the parent's unkeyed hand chain. Accept
        # only an exact weapon suffix and never discard a keyed parent.
        for q in pool:
            start=clip.count-len(q.ids)
            if (start>0 and q.ids==clip.ids[start:] and
                not clip.tracks[:start,:,1].any()):return [Part(q)]
    # Weapon and prop clips can point outside the player's own model set.
    # Require the full ordered joint sequence when no local reference matches.
    if not hasattr(source,"_legacy_motion_targets"):
        targets={}
        for key in catalog:
            if key.endswith(".tmd2"):
                for q in _rigs(source,key):targets.setdefault(q.ids,[]).append(q)
        source._legacy_motion_targets=targets
    poses=source._legacy_motion_targets.get(clip.ids,[])
    if not poses:return []
    for q in poses:
        if found:=re.search(r"/((?:pl|en)\d{3})_cos",q.archive):
            return _ninja_tuple(source,found[1],arc=="mot/minigame.tactpkg")
    return [Part(poses[0])]


def plan(source,archive,name,clip,title):
    if clip.camera:return []
    if source.game==10:return _ninja(source,archive.lower(),name,clip,title.lower())
    return _older(source,archive,clip,title)


def _palettes(b,w,indices,weights,bones):
    """TMD0 draws address palette-local joints, unlike TMD2."""
    refs=np.zeros_like(indices,dtype=int)
    seen=np.zeros(len(refs),bool)
    palette=material=None
    extra_joints=[]
    extra_vertices=[]
    new_count=len(refs)
    draws={}
    faces=np.frombuffer(b,"<u2",3*w[23],w[22]).reshape(-1,3)
    check(faces.max()<len(indices),"TMD0 face vertex")
    for command in np.frombuffer(b,"<u2",w[13],w[12]).tolist():
        op,slot=divmod(command,4096)
        if op==1:palette=material=None
        elif op==2:material=slot
        elif op==4:
            check(slot<w[17],"TMD0 palette")
            pos=w[16]+132*slot
            count=words(b,pos)[0]
            check(0<count<=32,"TMD0 palette size")
            palette=np.asarray(words(b,pos+4,count))
            check(palette.max()<bones,"TMD0 palette joint")
        elif op==3:
            check(slot<w[21] and palette is not None and material is not None,"TMD0 palette draw")
            count,start=words(b,w[20]+8*slot,2)
            count&=65535
            check(0<count and start+count<=len(faces),"TMD0 draw size")
            group=faces[start:start+count]
            ids=np.unique(group).astype(int)
            active=weights[ids]>0
            local=np.where(active,indices[ids],0)
            check(local.max()<len(palette),"TMD0 local joint")
            mapped=np.where(active,palette[local],0)
            # A single UI quad can be drawn repeatedly with different joint
            # palettes. Keep every draw and split only conflicting vertices.
            conflict=seen[ids]&(refs[ids]!=mapped).any(axis=1)
            if conflict.any():
                extra_joints.append(mapped[conflict])
                extra_vertices.append(ids[conflict])
                local=ids.copy()
                copied=conflict.sum()
                check(new_count+copied<=250000,"TMD0 palette vertices")
                local[conflict]=np.arange(new_count,new_count+copied)
                new_count+=copied
                group=local[np.searchsorted(ids,group)]
            draws.setdefault(material,[]).append(group)
            refs[ids[~conflict]]=mapped[~conflict]
            seen[ids]=True
    check(seen.all(),"TMD0 missing vertex")
    if not extra_vertices:return refs,None
    order=np.concatenate([np.arange(len(indices)),*extra_vertices])
    return np.concatenate([refs,*extra_joints]),(order,[np.concatenate(p) for p in draws.values()])


def _bind(source,rig):
    arc,key,n,offset=_records(source)[rig.index]
    check((arc,key)==(rig.archive,rig.name) and 160<=n<=96<<20,"TMD rig identity")
    with source.path(arc).open("rb") as f:
        f.seek(offset)
        b=f.read(n)
    ninja=source.game==10
    check(len(b)==n and b.startswith(b"tmd0"),"TMD rig data")
    return bind_bytes(b, ninja, rig.ids)


def bind_bytes(b, ninja, ids):
    """Use the same validated palette expansion for in-memory CPK/CAT members."""
    n = len(b)
    w=words(b,0,52 if ninja else 40)
    if ninja:
        inv_at,tree,count=w[42],w[43],w[46]
        start,nv=w[23],w[39]
        stride={0x2497:32,0x3497:36,0x34b7:44,0x359f:48,0x35bf:56,
                0xb59f:56,0x35ff:64}.get(w[1]>>16)
        check(w[10]==208 and w[47]==count and stride is not None,"TMD2 rig layout")
    else:
        inv_at,count,tree,repeat=w[33:37]
        nv,start=w[24:26]
        check(nv and repeat==count,"TMD0 rig count")
        stride,tail=divmod(max(w[26:33])+4-start,nv)
        check(not tail and 20<=stride<=36,"TMD0 rig stride")
    check(0<nv<=250000 and start+stride*nv<=n and 0<count==len(ids)<=512 and
          tree+24*count<=n and inv_at+64*count<=n,"TMD rig bounds")
    sk=np.ndarray((count,6),"<u4",b,tree)
    parents=sk[:,4].view("<i4").tolist()
    check(tuple(sk[:,0])==ids and all(-1<=p<i for i,p in enumerate(parents)),"TMD rig parents")
    inv=np.ndarray((count,4,4),"<f4",b,inv_at,(64,4,16)).astype(float)
    if not ninja:inv[:,:3,3]*=.01
    check(np.isfinite(inv).all() and np.allclose(inv[:,3],[0,0,0,1]),"TMD bind pose")
    bind=np.linalg.inv(inv)
    raw=np.ndarray((nv,stride),"u1",b,start)
    weights=raw[:,12:16]
    indices=raw[:,16:20]
    if ninja and w[1]>>31:
        weights=np.column_stack([weights,raw[:,20:24]])
        indices=np.column_stack([indices,raw[:,24:28]])
    weights=weights/255.
    expand=None
    if ninja:
        indices=np.where(weights>0,indices,0)
        check(indices.max()<count,"TMD2 joint")
        # Some CAT interface elements mix skinned and fixed quads.
        # A vertex without any weights remains in source space.
        rigid=weights.sum(axis=1)==0
        if rigid.any():
            check(w[1]>>16==0x2497,"TMD2 unweighted vertex")
            indices=indices.astype(int)
            indices[rigid,0]=count
            weights[rigid,0]=1.
    else:
        indices,expand=_palettes(b,w,indices,weights,count)
        if expand is not None:weights=weights[expand[0]]
    check(np.allclose(weights.sum(axis=1),1.),"TMD joint weight")
    return bind,inv,parents,indices,weights,expand


def _related(source,archive,name,index,clip,title,members):
    """Select siblings from the same package and time range by their source labels."""
    codes=("_hr","_hd","_wp00") if source.game==9 else ("_hr","_hd")
    clean=lambda k:re.sub(r"^\d+\s+","",k)
    track=clean(title)
    role=next((code for code in codes if track.endswith(code)),"")
    root=track[:-len(role)] if role else track
    siblings={role:clip}
    wanted={root+k:k for k in ("",*codes) if k!=role}
    if archive.lower().endswith(PACKAGES):
        for member in members:
            key=clean(member)
            if key not in wanted:continue
            other=_select(source,archive,name,index,member)[0]
            if other.last==clip.last:siblings[wanted[key]]=other
    elif archive.lower().endswith("_mot.cat") and source.game!=10:
        for key,suffix in wanted.items():
            other=_cat_take(source,archive,key)
            if other is not None and other.last==clip.last:siblings[suffix]=other
    return siblings


def _indices(parts,clip,siblings):
    """Keep ordered duplicates for an exact match and avoid animating an unrelated root."""
    for part in parts:
        target=part.rig.ids
        role="_hr" if part.attach and ("hair" in part.rig.name or
                                       part.rig.name.endswith("/data#1")) else "_hd" if part.attach else ""
        if part.socket is not None:role="_wp00"
        key=siblings.get(role)
        if key is None and (len(parts)==1 or set(target)==set(clip.ids)):key=clip
        if key is None:
            yield None,{}
        elif target==key.ids:
            yield key,{j:j for j in range(len(target))}
        else:
            by_id={}
            for j,label in enumerate(key.ids):by_id.setdefault(label,j)
            yield key,{j:by_id[label] for j,label in enumerate(target) if label in by_id}


def _skin(pose,clip,lookup,identity,unit,head=None):
    """Global animated frame times inverse bind, reusing static parent matrices."""
    from donor_motion import rotation
    bind,inv,parents=pose[:3]
    skin=[]
    if head is not None:
        rest,animated=head
        origin=np.eye(4)
        origin[:3,3]=rest
        back=np.eye(4)
        back[:3,3]=-rest
    else:animated=identity
    for j,p in enumerate(parents):
        inherit=skin[p] if p>=0 else animated
        i=lookup.get(j)
        if i is None or not clip.tracks[i,:,1].any():
            skin.append(inherit)
            continue
        keys=clip.pose(i)
        if not np.any(keys[:,:6]) and np.all(keys[:,6:]==1):
            skin.append(inherit)
            continue
        local=inv[p]@bind[j] if p>=0 else bind[j]
        sample=np.broadcast_to(local,identity.shape).copy()
        sample[:,:3,3]+=unit*keys[:,:3]
        sample[:,:3,:3]=local[:3,:3]@rotation(*keys[:,3:6].T)*keys[:,None,6:9]
        move=bind[p]@sample@inv[j] if p>=0 else sample@inv[j]
        if head is not None:move=origin@move@back
        skin.append(inherit@move)
    skin.append(identity)  # fixed, unweighted CAT interface quads
    return skin


def _palette(skin,joints,weights,poses,palette):
    table=np.zeros(len(skin),int)
    for j in np.unique(joints[weights>0]):
        frame=skin[j]
        if id(frame) not in palette:
            palette[id(frame)]=len(poses)
            poses.append(frame)
        table[j]=palette[id(frame)]
    return table[joints]


def _join(batch):
    """The WPF imported sampler consumes one mesh. Keep the original material links."""
    from import_motion import packed
    def floats(s,n):return np.frombuffer(base64.b64decode(s),"<f4").reshape(-1,n)
    def faces(a):return base64.b64encode(a.astype("<i4",copy=False).tobytes()).decode("ascii")
    textures={}
    points=[]
    normals=[]
    uv=[]
    parts=[]
    count=0
    for i,(scene,rig,shift,expand) in enumerate(batch):
        prefix=f"r{i}_"
        textures.update({prefix+key:value for key,value in scene["textures"].items()})
        mesh,=scene["meshes"]
        order,draws=expand if expand is not None else (slice(None),None)
        positions=floats(mesh["positions"],3)[order]+shift
        points.append(positions)
        normals.append(floats(mesh["normals"],3)[order])
        uv.append(floats(mesh["uv"],2)[order])
        if draws is not None:check(len(draws)==len(mesh["parts"]),"TMD0 draws")
        for j,part in enumerate(mesh["parts"]):
            tri=(np.frombuffer(base64.b64decode(part["indices"]),"<i4")
                 if draws is None else draws[j])
            check(tri.min()>=0 and tri.max()<len(positions),"TMD preview index")
            label=rig.name.split("/")[-1]+" · "+part["sourcePart"]
            parts.append(dict(part,texture=prefix+part["texture"],indices=faces(tri+count),
                              sourcePart=label))
        count+=len(positions)
    check(count<=250000 and len(textures)<=256,"TMD preview size")
    model=dict(positions=packed(np.concatenate(points)),normals=packed(np.concatenate(normals)),
               uv=packed(np.concatenate(uv)),parts=parts)
    return dict(textures=textures,meshes=[model],missingDiffuse=0,textureIssues=[]),points


def _visible(mesh,visibility,skin,refs,w):
    """Split overlapping portrait draws so blinks and speech can switch independently."""
    parts=mesh["meshes"][0]["parts"]
    check(len(parts)==visibility.count and all("portraitLayer" in p for p in parts),
          "BTMV portrait draws")
    poses=list(skin)
    cache={}
    order=[]
    draws=[]
    mapped=[]
    count=0
    for part,visible in zip(parts,visibility.rows):
        triangles=np.frombuffer(base64.b64decode(part["indices"]),"<i4")
        ids,indices=np.unique(triangles,return_inverse=True)
        check(ids.min()>=0 and ids.max()<len(refs),"BTMV vertex")
        draws.append(indices.reshape(-1,3)+count)
        count+=len(ids)
        check(count<=250000,"BTMV vertex count")
        order.append(ids)
        joints=refs[ids].copy()
        if not visible.all():
            # Zero area keeps a hidden draw out of the depth buffer without
            # changing the index list or removing its source material link.
            mask=visible.tobytes()
            table=np.arange(len(skin))
            for j in np.unique(joints[w[ids]>0]):
                key=(id(skin[j]) if visible.any() else 0,mask)
                if key not in cache:
                    check(len(cache)<1024 and (len(cache)+1)*len(visible)<=3600*129,"BTMV palette size")
                    cache[key]=len(poses)
                    poses.append(skin[j]*visible[:,None,None])
                table[j]=cache[key]
            joints=table[joints]
        mapped.append(joints)
    order=np.concatenate(order)
    return poses,np.concatenate(mapped),w[order],(order,draws)


def render(source,archive,name,index,clip,title,members,parts,*,visibility=None):
    from donor_legacy_model import model
    from import_motion import packed
    n=len(clip.frames)
    check(2<=n<=3600,"TMO frame count")
    check(visibility is None or (visibility.last==clip.last and len(parts)==1),"BTMV clip")
    unit=1. if source.game==10 else .01
    identity=np.broadcast_to(np.eye(4),(n,4,4))
    siblings=_related(source,archive,name,index,clip,title,members) if len(parts)>1 else {"":clip}
    poses=[]
    palette={}
    joints=[]
    weights=[]
    batch=[]
    head=None
    sockets={}
    seen=set()
    for part,(track,lookup) in zip(parts,_indices(parts,clip,siblings)):
        rig=part.rig
        check(not part.attach or head is not None,"TMO head socket")
        if track is clip:seen.update(lookup.values())
        pose=_bind(source,rig)
        bind,inv,parents,refs,w,expand=pose
        mount=head if part.attach else None
        if part.socket is not None:
            check(part.socket in sockets,"TMO weapon socket")
            mount=sockets[part.socket]
            if track is clip:seen.update(range(len(clip.ids)-len(rig.ids)))
        skin=_skin(pose,track,lookup,identity,unit,mount)
        if not batch:
            for other in parts:
                if other.socket is not None:
                    j=rig.ids.index(other.socket)
                    sockets[other.socket]=(bind[j,:3,3],skin[j])
        if not batch and 165002967 in rig.ids:
            j=rig.ids.index(165002967)
            head=(bind[j,:3,3],skin[j])
        mesh=model(source,rig.archive,rig.name,rig.index)
        if visibility is not None:
            check(expand is None,"BTMV palette")
            skin,refs,w,expand=_visible(mesh,visibility,skin,refs,w)
        joints.append(_palette(skin,refs,w,poses,palette))
        weights.append(w)
        batch.append((mesh,rig,mount[0] if mount else 0.,expand))
    check(seen and poses,"TMO matching joint")
    if len(poses)==1:poses.append(identity)
    check(len(poses)<=1024 and n*len(poses)<=3600*129,"TMO palette size")
    matrices=np.stack(poses,axis=1)[:,:,:3,:]
    check(np.isfinite(matrices).all() and np.abs(matrices).max()<1e9,"TMO matrix")
    width=max(q.shape[1] for q in weights)
    def merge(arrays):
        return np.concatenate([np.pad(q,((0,0),(0,width-q.shape[1]))) for q in arrays])
    scene,points=_join(batch)
    if visibility is not None:
        for part in scene["meshes"][0]["parts"]:part.pop("portraitLayer",None)
    check(all(len(p)==len(w) for p,w in zip(points,weights)),"TMO vertex count")
    imported=dict(frames=n,step=1/60,bones=len(poses),influences=width,
                  points=scene["meshes"][0]["positions"],joints=packed(merge(joints)),
                  weights=packed(merge(weights)),matrices=packed(matrices))
    absent=[f"0x{code:08X}" for i,code in enumerate(clip.ids) if i not in seen and clip.tracks[i,:,1].any()]
    if absent:imported["missingChannels"]=absent
    scene["animation"]=dict(controller=title,floorY=float(min(p[:,1].min() for p in points)),imported=imported)
    return scene
