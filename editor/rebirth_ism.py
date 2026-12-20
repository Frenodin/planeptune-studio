"""Checked reader for skinned Re;Birth, VII and PS3 ISM2."""
import struct
import numpy as np


def require(test, label):
    if not test:
        raise ValueError(f"ISM2 · {label}")


def skin_parents(offsets,by_offset,unweighted):
    """Keep global inverse binds intact while omitting unbound intermediaries."""
    links=[]
    for i in range(len(offsets)):
        pos=offsets[i]
        seen=set()
        while pos not in by_offset and pos in unweighted:
            require(pos not in seen and len(seen)<256,"unweighted parent chain")
            seen.add(pos)
            pos=unweighted[pos]
        links.append(by_offset.get(pos,-2))
    return links


def signed_seam(ps3,vertices,normals,uv,joints,weights):
    """Victory has one repeated UV seam with signed, normalized coefficients."""
    rows=np.flatnonzero((weights<0).any(axis=1))
    if not len(rows):return []
    require(ps3==16 and len(rows)==2 and weights.min()>=-1.28 and weights.max()<=2.03,"weights")
    i,j=rows
    require(all(np.array_equal(a[i],a[j]) for a in (vertices,normals,joints,weights))
            and not np.array_equal(uv[i],uv[j]),"signed seam")
    return rows.tolist()


def parse(data, *, vii=False, ps3=0, reverse=False, equipment=False):
    order='>' if ps3 else '<'
    if ps3:
        require(not vii and ps3 in (15,16) and data[4:8]==(b'\0\1\0\0' if ps3==15 else b'\1\0\0\0'), 'PS3 version')
    def ints(off,n=1):
        require(0<=off<=len(data)-4*n and 0<=n<=65536,"offset")
        return struct.unpack_from(f"{order}{n}I",data,off)

    def children(off,tag=None):
        kind,width,count=ints(off,3)
        require(tag is None or tag==kind,f"node {kind:x}")
        require(12<=width<=128 and width%4==0,"header")
        return ints(off+width,count)

    def array(off,n,dtype):
        require(0<=off<=len(data)-n*np.dtype(dtype).itemsize and n>=0,"array")
        return np.frombuffer(data,dtype=order+dtype[1:] if ps3 and dtype.startswith("<") else dtype,offset=off,count=n)

    require(data[:4]==b"ISM2" and ints(16)[0]==len(data),"signature / length")
    count=ints(20)[0]
    require(0<count<=64,"sections")
    sections=dict(zip(*[iter(ints(32,2*count))]*2))
    require(len(sections)==count and {33,3,11,50}.issubset(sections),"missing section")
    names=[]
    for p in children(sections[33],33):
        stop=data.find(b"\0",p,p+1024)
        require(stop>=p,"string")
        names.append(data[p:stop].decode("cp932"))
    def name(n):
        require(n<len(names),"name index")
        return names[n]

    skin,=children(sections[50],50)
    bind,=children(skin,49)
    joint_ids,matrices=children(bind,48)
    count=ints(joint_ids+8)[0]
    require(0<count<=256 and ints(matrices+8)[0]==16*count,"bind count")
    identifiers=array(joint_ids+32,count,"<u2")
    inverse=array(matrices+32,16*count,"<f4").reshape(-1,4,4).astype(float)
    require(np.isfinite(inverse).all() and np.allclose(inverse[:,3,:],[0,0,0,1]) and
            np.allclose(np.linalg.det(inverse),1,atol=.05 if not vii and not ps3 else .001),"bind pose")
    rest=np.linalg.inv(inverse)
    # RED's donor joints carry a small scale. SvS stores rotations only.
    if not np.allclose(np.linalg.det(inverse),1,atol=.001):
        left,scale,right=np.linalg.svd(rest[:,:3,:3])
        require(np.max(np.abs(scale-1))<.06,"joint scale")
        rest[:,:3,:3]=left@right
        inverse=np.linalg.inv(rest)
    bones=[None]*count
    parent_offsets={}
    by_offset={0:-1}
    unweighted={}
    materials={}
    for offset in children(sections[3],3):
        node=ints(offset,16)
        idx=node[11]
        if idx!=0xffffffff:
            require(idx<count and bones[idx] is None and identifiers[idx]==node[4 if vii else 5],"bone identifier")
            bones[idx]=name(node[3])
            parent_offsets[idx]=node[7]
            by_offset[offset]=idx
        elif not vii and ps3!=16 and node[0]==5 and node[7]:
            # Some skirt chains have a real intermediate joint that is
            # intentionally absent from the vertex binding table.
            unweighted[offset]=node[7]
        for child in children(offset):
            if ints(child)[0]==0x4c:
                for link in children(child):
                    _,_,_,group,material=ints(link,5)
                    materials[group]=name(material)
    require(all(bones) and len(set(bones))==count,"bone names")
    # Keep the original ISM2 names aligned with the bind pose. VII CL3
    # channels use those names, even when the editor uses zero-based spines.
    source_bones=bones
    if vii and "spine_03" in bones:
        aliases={"spine_01":"spine_00","spine_02":"spine_01","spine_03":"spine_02"}
        for side in ("R_","L_"):
            aliases.update({side+"arm_01":side+"arm",side+"arm_02":side+"elbow"})
        bones=[aliases.get(b,b).replace("_pinky_","_pinkey_") for b in bones]
        require(len(set(bones))==count,"ambiguous VII skeleton")
    parents=skin_parents(parent_offsets,by_offset,unweighted)
    if (ps3==15 or reverse) and "root" in bones and parents[bones.index("root")]==-2:
        root=bones.index("root")
        # mk2 has an unweighted scene node above the root.
        node=ints(parent_offsets[root],12)
        require(node[0]==(5 if reverse else 4) and node[7]==0 and node[11]==0xffffffff,"scene root")
        parents[root]=-1
    require(parents.count(-1)==1 and -2 not in parents,"parent")
    for idx in range(count):
        seen=set()
        while idx!=-1:
            require(idx not in seen,"cyclic hierarchy")
            seen.add(idx)
            idx=parents[idx]

    obj,=children(sections[11],11)
    if ps3:geom,texcoord,skin,*groups=children(obj,10)
    else:
        geom,skin,*groups=children(obj,10)
        while ints(children(skin)[0],5)==(8,2,18,4,0):
            require(not vii and ints(skin+16)[0]==ints(geom+16)[0],"extra UV")
            skin,*groups=groups
    n=ints(geom+16)[0]
    require(n==ints(skin+16)[0] and 0<n<=(200000 if vii else 65536),"vertex count")
    def stream(off,layout):
        fields=[ints(i,6) for i in children(off,89)]
        if vii:
            layout=[(a,b,c+65536,d,e) for a,b,c,d,e in layout]
        require([v[:5] for v in fields]==layout and len({v[5] for v in fields})==1,"vertex layout")
        stride=layout[0][3]
        return array(fields[0][5],n*stride,"u1").reshape(n,stride)
    if ps3:
        stride=48 if ps3==15 else 32
        layout=[(0,3,12,stride,0),(2,3,18,stride,12),(14,3,18,stride,18)]
        if ps3==15:layout.append((15,3,18,stride,24))
        raw=stream(geom,layout+[(3,4,18,stride,30 if ps3==15 else 24)])
        vertices=raw[:,:12].copy().view(">f4").astype(float)
        normals=raw[:,12:18].copy().view(">f2").astype(float)
        field,=children(texcoord,89)
        # A zero stride denotes the tightly packed half2 stream, including
        # the mk2 costumes retained in Victory. Verify both descriptors.
        step=ints(texcoord+20)[0]
        require(ints(texcoord+16)[0]==n and step in (0,4)
                and ints(field,5)==(8,2,18,step,0),"PS3 UV")
        uv=array(ints(field+20)[0],2*n,"<f2").reshape(-1,2).astype(float)
    else:
        raw=stream(geom,[(0,3,12,32,0),(2,4,18,32,12),(14,4,18,32,20),(3,4,3,32,28)])
        vertices=raw[:,:12].view("<f4").copy()
        packed=raw[:,12:28].view("<f2").astype("<f4")
        normals=packed[:,:3]
        uv=packed[:,[3,7]]
    require(np.isfinite(uv).all() and np.max(np.abs(uv))<16,"UV")
    if ps3:
        raw=stream(skin,[(7,4,5,32,0),(1,4,12,32,8)])
        joints=raw[:,:8].copy().view(">u2")
        weights=raw[:,8:24].copy().view(">f4").astype(float)
    elif vii:
        k=ints(children(skin)[0],2)[1]
        require(k in (4,8),"VII influences")
        stride=32 if k==4 else 48
        raw=stream(skin,[(7,k,5,stride,0),(1,k,12,stride,k*2)])
        joints=raw[:,:k*2].view("<u2").copy()
        weights=raw[:,k*2:k*6].view("<f4").copy()
    else:
        raw=stream(skin,[(7,4,3,32,0),(1,4,12,32,4)])
        joints=raw[:,:4].copy()
        weights=raw[:,4:20].view("<f4").copy()
    require(np.isfinite(weights).all() and np.allclose(weights.sum(axis=1),1,atol=.0001)
            and joints[weights!=0].max()<count,"weights")
    signed=signed_seam(ps3,vertices,normals,uv,joints,weights)
    joints[weights==0]=0
    if ps3:joints=joints.astype("u1")
    if vii:
        # The SvS rig builder uses four normalized influences per vertex.
        top=np.argsort(-weights,axis=1,kind="stable")[:,:4]
        joints=np.take_along_axis(joints,top,axis=1).astype("u1")
        weights=np.take_along_axis(weights,top,axis=1)
        weights/=weights.sum(axis=1,keepdims=True)
    parts={}
    for group in groups:
        if ints(group)[0]==110:
            continue
        label=materials.get(ints(group+12)[0])
        require(label and label not in parts,"material link")
        indices=children(group,70)[0]
        tag,length,total,dtype,_=ints(indices,5)
        require((tag,length)==(69,20) and dtype in ((65541,65543) if vii else (5,)) and 0<total<=1000000 and total%3==0,"triangles")
        faces=array(indices+length,total,"<u4" if dtype==65543 else "<u2").reshape(-1,3)
        require(faces.max()<n,"vertex index")
        label=label.removesuffix("_c").lower().lstrip("_").replace("specail_","special_").replace("special_00","special_")
        if label.startswith("special_") and label[8:].isdigit():
            label=f"special_{int(label[8:]):02}"
        if ps3==15 and label=="fase":label="face"
        require(label not in parts,"duplicate material")
        parts[label]=faces.astype("<i4")
    # Some meshes keep unused vertices with zero normals or invalid padding.
    dropped=0
    if (vii or reverse) and not np.isfinite(vertices).all():
        # Discard only faces that refer to unusable positions, with a hard loss limit.
        valid=np.isfinite(vertices).all(axis=1)
        require((~valid).sum()<=min(64,n//100),"invalid positions")
        for key,faces in parts.items():
            kept=faces[valid[faces].all(axis=1)]
            require(len(kept)>0 and len(kept)>=len(faces)*.98,"invalid triangles")
            dropped+=len(faces)-len(kept)
            parts[key]=kept
    if reverse:
        normals[~np.isfinite(normals).all(axis=1)]=0
    used=np.unique(np.concatenate([f.ravel() for f in parts.values()]))
    require(np.isfinite(vertices[used]).all() and np.max(np.abs(vertices[used]))<100 and
            np.isfinite(normals[used]).all(),"geometry")
    unused=np.ones(n,dtype=bool)
    unused[used]=False
    if unused.any():
        vertices[unused]=vertices[used[0]]
        normals[unused]=normals[used[0]]
    lengths=np.linalg.norm(normals,axis=1)
    if np.any(lengths<.001):
        calculated=np.zeros_like(normals)
        for indices in parts.values():
            a,b,c=vertices[indices].transpose(1,0,2)
            v=np.cross(b-a,c-a)
            for column in indices.T:np.add.at(calculated,column,v)
        mask=lengths<.001
        norm=np.linalg.norm(calculated[mask],axis=1,keepdims=True)
        normals[mask]=np.where(norm>1.e-10,calculated[mask]/np.maximum(norm,1.e-10),[0,1,0])
    require(np.allclose(np.linalg.norm(normals,axis=1),1,atol=.003),"normals")
    if "a_hair" in parts and "hair" not in parts and not (vii or ps3 or equipment or reverse):
        # The source material name in Re;Birth 1 and 2 differs from its
        # linked hair_c.psd. Require the actual surface before using hair_c.
        from donor_static import rigid
        refs=rigid(data,bind_pose=True)["surfaces"]
        require(refs.get("a_hair")==["hair_c.psd"],"hair material")
        parts["hair"]=parts.pop("a_hair")
    if vii and "hair_s" in parts and "hair" in parts:
        from donor_static import rigid
        refs=rigid(data,bind_pose=True)["surfaces"]
        require(refs.get("hair_s")==refs.get("hair")==["hair_c.dds","hair_m.dds"],"VII hair surfaces")
        parts["hair"]=np.concatenate((parts["hair"],parts.pop("hair_s")))
    if equipment:
        require(not (ps3 or reverse) and len(parts)==1,"equipment material set")
    elif ps3:
        if ps3==15 and "eye" in parts and "face" not in parts:
            from donor_static import rigid
            refs=rigid(data,ps3=True,bind_pose=True)["surfaces"]
            require(refs.get("eye")==["face_c.dds"],"mk2 face material")
            parts["face"]=parts.pop("eye")
        require({"body","hair","face"}<=set(parts)<={"body","hair","face","logo","book","item_model","tel","ling"},list(parts))
    elif reverse:
        require({"body","hair","face"}<=set(parts)<={"body","hair","face","skin","tel","lambert1","case1","case","acce","body1","special_02","weapon"},list(parts))
    elif vii:
        require({"hair","face"}<=set(parts)<=
                {"body","body1","hair","face","skin","tel","parts","special_01","special_02","special_03"},"VII material set")
        # The ANM face render target has its vertical origin at the bottom.
        uv[np.unique(parts["face"]),1]=1-uv[np.unique(parts["face"]),1]
    else:
        require({"hair","face"}<=set(parts)<={"body","hair","face","skin","tel","case","acce","body1","special_02","weapon"},"material set")
    mesh=dict(nextArmor=vii and "parts" in parts,vertices=vertices,normals=normals,uv=uv,parts=parts,bones=bones,parents=parents,
              inverse=inverse,rest=rest,joints=joints,weights=weights)
    if vii:
        mesh["sourceBones"]=source_bones
    if reverse:
        mesh["reverse"]=True
    if signed:
        mesh["signedWeightVertices"]=signed
    if dropped:
        mesh.update(skippedTriangles=dropped,invalidPositions=int((~valid).sum()))
    return mesh
