"""Bind source vertices to the local SvS prototype's rest skeleton."""
import re
import numpy as np
from model_preview import local_matrix, prefab_transform
from animation_source import animation_source

MAP={"root":"Hips","spine_00":"Spine","spine_01":"Spine1","spine_02":"Spine2",
     "neck":"Neck","head":"Head"}
for short,side in (("L","Left"),("R","Right")):
    for source,target in (("leg_01","UpLeg"),("leg_02","Leg"),("foot_01","Foot"),("toe","ToeBase"),
                          ("shoulder","Shoulder"),("arm","Arm"),("elbow","ForeArm"),("hand","Hand")):
        MAP[short+"_"+source]=side+target
    for source,target in (("thumb","Thumb"),("index","Index"),("middle","Middle"),
                          ("ring","Ring"),("pinkey","Pinky")):
        for i in range(1,4):
            MAP[f"{short}_{source}_{i:02}"]=f"{side}Hand{target}{i}"


def prototype(assets,hdd,hero=1):
    row=next(r for r in assets.rows("DbCharaPlayer")[1] if r["id_"]==hero)
    variant="trans" if hdd else "base"
    key=f'C{row[variant+"_model_num_"]:04}_{row[variant+"_color_num_"]:03}'
    prefab,=[m["asset"] for m in assets.character_prefabs[key] if "/Language/" not in m["asset"]]
    root=prefab_transform(assets,prefab)
    nodes={}
    def visit(t,parent,mat):
        world=mat@local_matrix(t)
        name=t.m_GameObject.read().m_Name
        nodes[name]=(parent,world)
        for ch in t.m_Children:
            visit(ch.read(),name,world)
    visit(root,None,np.eye(4))
    return nodes,animation_source(assets,prefab,[])


_labels={v.lower():k for k,v in MAP.items()}
_labels.update({k.replace("_","").lower():k for k in MAP})
_labels.update(pelvis="root",upperchest="spine_02")
for side,long in (("L","left"),("R","right")):
    for label,local in (("upperarm","arm"),("lowerarm","elbow"),("upperleg","leg_01"),
                        ("lowerleg","leg_02"),("thigh","leg_01"),("calf","leg_02"),("wrist","hand")):
        _labels[long+label]=side+"_"+local


def repair_chain(names,parents):
    # Recover only a unique intermediate joint bounded by two known neighbours.
    n=len(names)
    if len(parents)!=n or any(not -1<=p<n for p in parents):raise ValueError("Skeleton parent")
    for i in range(n):
        seen=set()
        while i!=-1:
            if i in seen:raise ValueError("Skeleton cycle")
            seen.add(i)
            i=parents[i]
    out=list(names)
    for side in "LR":
        for chain in (("shoulder","arm","elbow","hand"),("leg_01","leg_02","foot_01","toe")):
            keys=[side+"_"+k for k in chain]
            for a,b,c in zip(keys,keys[1:],keys[2:]):
                if b in out or out.count(a)!=1 or out.count(c)!=1:continue
                idx=parents[out.index(c)]
                if idx>=0 and out[idx] not in MAP and parents[idx]==out.index(a):
                    out[idx]=b
    return out


def canonical_bones(names,parents=None):
    """Known GBNL actor rigs use several labels for the same joints."""
    aliases={}
    if "spine_03" in names and "spine_00" not in names:
        aliases.update(spine_01="spine_00",spine_02="spine_01",spine_03="spine_02")
    if "waist" in names and not any(b.startswith("spine_") for b in names):
        if "chest02" in names:
            aliases.update(waist="spine_00",chest01="spine_01",chest02="spine_02")
        else:
            aliases.update(waist="spine_01",chest="spine_02",spine="spine_00")
    for side in "LR":
        prefix=side+"_"
        for old,new in (("leg","leg_01"),("leg01","leg_01"),("leg02","leg_02"),("armup","arm"),
                        ("armdown","elbow"),("arm_01","arm"),("arm_02","elbow"),("foot","foot_01")):
            if prefix+new not in names:aliases[prefix+old]=prefix+new
        for old,new in (("shoulder","shoulder"),("armUp","arm"),("armDown","elbow"),("hand","hand"),
                        ("legUp","leg_01"),("legDown","leg_02"),("foot","foot_01"),("toe","toe"),("footToe","toe")):
            if prefix+new not in names:aliases[old+"_"+side]=prefix+new
        for code,finger in zip("ABCDE",("thumb","index","middle","ring","pinkey")):
            for j in (1,2,3):
                dest=f"{prefix}{finger}_{j:02}"
                if dest in names:continue
                for src in (f"{prefix}finger_{code.lower()}_{j-1:02}", f"finger{code}{side}_{j:02}",
                            f"finger{code}_{side}{j:02}",dest.replace("pinkey","pinky")):
                    if src in names or "bone_"+src in names:
                        aliases[src if src in names else "bone_"+src]=dest
                        break
    out=[aliases.get(k,k) for k in names]
    for i,k in enumerate(out):
        if k in MAP:continue
        label=re.sub(r"[^a-z0-9]","",k.split(":")[-1].split("|")[-1].lower())
        label=re.sub(r"^(character1|mixamorig|bip001|bip01)","",label)
        if label in _labels:
            dest=_labels[label]
            if dest not in names and not (k=="spine" and "spine_00" in out):
                out[i]=dest
    return out if parents is None else repair_chain(out,parents)


OPTIONAL={k for k in MAP if "Hand" in MAP[k] and not MAP[k].endswith("Hand")}
OPTIONAL.update(("spine_00","spine_01","L_shoulder","R_shoulder","L_toe","R_toe"))


def layout(mesh):
    import hashlib,json
    names=canonical_bones(mesh["bones"],mesh["parents"])
    rows=[dict(index=i,source=s,parent=int(mesh["parents"][i]),auto=n if n in MAP else "")
          for i,(s,n) in enumerate(zip(mesh["bones"],names))]
    signature=hashlib.sha256(json.dumps([rows,MAP],sort_keys=True).encode()).hexdigest()
    return dict(signature=signature,rows=rows,targets=MAP,required=sorted(set(MAP)-OPTIONAL))


def resolved_bones(mesh):
    saved=mesh.get("boneMap")
    if saved is None:return canonical_bones(mesh["bones"],mesh["parents"])
    data=layout(mesh)
    if (not isinstance(saved,dict) or saved.get("version")!=1 or saved.get("signature")!=data["signature"]
            or not isinstance(saved.get("changes"),dict)):
        raise ValueError("Skeleton changed · reopen Bone mapping")
    rows=data["rows"]
    changes=saved["changes"]
    if set(changes)-{str(r["index"]) for r in rows}:raise ValueError("Skeleton index")
    names=[]
    for r in rows:
        key=str(r["index"])
        name=changes.get(key,r["auto"])
        if not isinstance(name,str) or (name and name not in MAP):raise ValueError("Skeleton target")
        names.append(name or ("unmapped_"+key if r["auto"] else r["source"]))
    if len(set(names))!=len(names) or set(data["required"])-set(names):
        raise ValueError("Skeleton · ambiguous or missing target")
    return names


def target_weights(mesh,names,rest,world):
    """Keep Victory's signed source seam intact and verify an equivalent SvS driver."""
    joints,weights=mesh["joints"],mesh["weights"]
    if not mesh.get("signedWeightVertices"):
        return joints,weights,[]
    joints,weights=joints.copy(),weights.copy()
    changes=[]
    for row in np.flatnonzero((weights<0).any(axis=1)):
        drivers=set()
        active=joints[row][weights[row]!=0]
        for i in active:
            while i>=0 and names[i] not in MAP:
                i=mesh["parents"][i]
            drivers.add(i)
        if len(drivers)!=1 or -1 in drivers or not np.isclose(weights[row].sum(),1,atol=1.e-6):
            raise ValueError("Signed weights · incompatible drivers")
        driver=int(drivers.pop())
        # All three strands are fixed children of the same head in SvS.
        # Every target pose applies the same world delta to all three.
        delta=world[driver]@np.linalg.inv(rest[driver])
        if names[driver]!="head" or not np.allclose(
                world[active]@np.linalg.inv(rest[active]),delta,rtol=0,atol=1.e-7):
            raise ValueError("Signed weights · inconsistent bind matrices")
        changes.append(dict(index=int(row),joints=joints[row].tolist(),weights=weights[row].tolist(),
                            driver=driver))
        joints[row]=driver,0,0,0
        weights[row]=1,0,0,0
    return joints,weights,changes


def convert(mesh,target,*,own_rest=False):
    # Source geometry faces +Z, left hand at +X. Unity's LeftHand is on -X.
    reflection=np.diag([-1.,1.,1.,1.])
    rest=reflection@mesh["rest"]@reflection
    world=rest.copy()
    names=resolved_bones(mesh)
    parents=mesh["parents"]
    mapped=["Character1_"+MAP[n] if n in MAP else "RB_"+n for n in names]
    missing=set(MAP)-set(names)
    optional=OPTIONAL
    if missing-optional or len(set(mapped))!=len(names):
        duplicates=sorted({b for b in mapped if mapped.count(b)>1})
        raise ValueError(f"Skeleton · missing {sorted(missing-optional)} · ambiguous {duplicates}")
    def attach(i):
        if names[i] in MAP:
            world[i]=target[mapped[i]][1]
            if own_rest:
                # The player copies world rotations. Keep the artist's pivots.
                world[i,:3,3]=rest[i,:3,3]
        elif parents[i]>=0:
            attach(parents[i])
            world[i]=world[parents[i]]@np.linalg.inv(rest[parents[i]])@rest[i]
    for i in range(len(names)):
        attach(i)
    xyz=mesh["vertices"].copy()
    xyz[:,0]*=-1
    # NEXT has extended boots. Raising vertices alone displaces the mesh
    # relative to the bind pose, so the presentation offset is applied at runtime.
    props=mesh.get("rigidAttachments",())
    floor=xyz[:props[0][0],1].min() if props else xyz[:,1].min()
    if not mesh.get("nextArmor"):xyz[:,1]-=floor
    normals=mesh["normals"].copy()
    normals[:,0]*=-1
    # Match the grip without compressing the torso or the face.
    for side,sign in (("L",-1),("R",1)):
        if own_rest:continue
        joint=names.index(side+"_hand")
        reach=sign*rest[joint,0,3]
        influence=np.clip((sign*xyz[:,0]-.19)/(reach-.19),0,1)
        if mesh.get("nextArmor") or mesh.get("armOnly"):
            # Only adjust reach for arm descendants, never the wings.
            arm=names.index(side+"_arm")
            def on_arm(b):
                while b>=0 and b!=arm:b=parents[b]
                return float(b==arm)
            influence*=(np.array([on_arm(i) for i in range(len(names))])[mesh["joints"]]*mesh["weights"]).sum(axis=1)
        xyz+=influence[:,None]*(world[joint,:3,3]-rest[joint,:3,3])
    # A bound prop must move as one piece even where its width overlaps
    # the arm's reach adjustment. Keep its original offset from the grip.
    for start,end,joint in props:
        xyz[start:end]=mesh["vertices"][start:end]*[-1.,1.,1.]+(world[joint,:3,3]-rest[joint,:3,3])
    if not np.all(np.isfinite(world)) or not np.allclose(np.linalg.det(world),1,atol=.002):
        raise ValueError("Invalid target bone matrices")
    bones=[]
    for i,n in enumerate(names):
        matrix=world[i] if parents[i]<0 else np.linalg.inv(world[parents[i]])@world[i]
        bones.append(dict(name=mapped[i],parent=parents[i],local=matrix.ravel().tolist()))
    for short,side in (("L","Left"),("R","Right")):
        socket=f"LOC_W{short}01"
        parent,matrix=target[socket]
        if parent!="Character1_"+side+"Hand":
            raise ValueError(socket)
        bones.append(dict(name=socket,parent=mapped.index(parent),
                          local=(np.linalg.inv(target[parent][1])@matrix).ravel().tolist()))
    # Retain SvS animation paths for fingers absent in a low-detail donor rig.
    # Only source joints are included in the skinned mesh and its weight table.
    helper_world={}
    for key in MAP:
        if key not in missing:continue
        name="Character1_"+MAP[key]
        parent,matrix=target[name]
        indices={b["name"]:i for i,b in enumerate(bones)}
        if parent not in indices:raise ValueError("Missing parent "+parent)
        idx=indices[parent]
        if own_rest:
            # Missing optional drivers have no weights. Leave original joint positions intact.
            origin=world[idx] if idx<len(names) else helper_world[idx]
            matrix=matrix.copy()
            matrix[:3,3]=origin[:3,3]
            helper_world[len(bones)]=matrix
        else:origin=target[parent][1]
        bones.append(dict(name=name,parent=idx,local=(np.linalg.inv(origin)@matrix).ravel().tolist()))
        for i,bone in enumerate(bones[:len(names)]):
            if bone["parent"]==idx and bone["name"] in target and target[bone["name"]][0]==name:
                bone.update(parent=len(bones)-1,local=(np.linalg.inv(matrix)@world[i]).ravel().tolist())
    uv=mesh["uv"].copy()
    uv[:,1]=1-uv[:,1]
    result=dict(bones=bones,vertexCount=len(xyz),boneCount=len(names))
    joints,weights,collapsed=target_weights(mesh,names,rest,world)
    arrays=[xyz.astype("<f4"),normals.astype("<f4"),uv.astype("<f4"),joints,weights.astype("<f4")]
    result["parts"]=[]
    for k,f in mesh["parts"].items():
        result["parts"].append(dict(name=k,count=int(f.size)))
        arrays.append(f[:,::-1].astype("<i4"))
    return result,b"".join(v.tobytes() for v in arrays),dict(
        **({"signedSeams":collapsed} if collapsed else {}),
        **{k:mesh[k] for k in ("skippedTriangles","invalidPositions") if k in mesh},
        mapping={n:"Character1_"+m for n,m in MAP.items()},prototypeOnly=sorted(missing),
        repairs=[dict(index=i,source=old,target=k) for i,(old,k) in enumerate(zip(mesh["bones"],names)) if old!=k],
        inherited=[n for n in names if n not in MAP],floor=float(xyz[:,1].min()),
        height=float(xyz[:,1].max()),bindError=float(abs(world@np.linalg.inv(world)-np.eye(4)).max()),
        anchors={n:world[names.index(n),:3,3].tolist() for n in
                 ("root","head","L_hand","R_hand","L_foot_01","R_foot_01")})

