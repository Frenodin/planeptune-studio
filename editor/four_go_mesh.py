"""Cooked UE4 LOD0, per-section palettes and socket attachment for n00 / g00."""
import struct
import numpy as np
from rebirth_rig import convert, MAP
from four_go import check, ii, Package, texture, meshes

ALIASES=dict(hips="root",lback="spine_00",uback="spine_01",thorax="spine_02",neck="neck",head="head")
for side in "LR":
    for src,key in zip("clavicle shoulder elbow hand groin knee ankle toe".split(),
                       "shoulder arm elbow hand leg_01 leg_02 foot_01 toe".split()):
        ALIASES[src+"_"+side]=side+"_"+key
    for letter,key in zip("ABCDE","thumb index middle ring pinkey".split()):
        for j in range(3):ALIASES[f"finger_{side}_{letter}0{j}"]=f"{side}_{key}_0{j+1}"


def rest(pose,parents,*,matrices=False):
    result=[]
    for (x,y,z,w,tx,ty,tz,sx,sy,sz),p in zip(pose,parents):
        check(abs(x*x+y*y+z*z+w*w-1)<.001 and min(sx,sy,sz)>0,"bone transform")
        m=np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w),tx],
                    [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w),ty],
                    [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y),tz],
                    [0,0,0,1]])*[sx,sy,sz,1]
        result.append(m if p<0 else result[p]@m)
    return np.stack(result) if matrices else np.stack(result)[:,:3,3]


def decode(b):
    a=Package(b)
    s=b.find(b"\xff"*4,a.start)-12
    check(s>a.start and "SkeletalMesh" in a.names,"SkeletalMesh")
    n=ii(b,s)
    check(1<=n<=256 and ii(b,s+4+12*n)==n and s+22+64*n<len(b),"reference skeleton")
    bones=[a.name(ii(b,s+4+12*k)) for k in range(n)]
    parents=[ii(b,s+12+12*k) for k in range(n)]
    check(len(set(bones))==n and parents[0]==-1 and all(0<=parents[k]<k for k in range(1,n)),"parents")
    pose=np.frombuffer(b,dtype="<f4",count=10*n,offset=s+8+12*n).astype(float).reshape(n,10)
    check(np.isfinite(pose).all(),"pose")
    q=s+12+64*n
    count=ii(b,q+6)
    check(ii(b,q)==1 and 1<=count<=32 and s-12*count-4>=a.start and ii(b,s-12*count-4)==count,"LOD0")
    mats=[a.ref(s-12*count+12*i) for i in range(count)]
    q+=10
    sections=[]
    indices=vertices=maximum=0
    for k in range(count):
        check(q+56<=len(b),"section")
        mat,first,tri=struct.unpack_from("<HII",b,q+2)
        base,j=struct.unpack_from("<II",b,q+24)
        check(mat<count and first==indices and 0<tri<500000 and base==vertices and
              0<j<=n and q+56+2*j<=len(b),"section bounds")
        palette=np.frombuffer(b,dtype="<u2",count=j,offset=q+32)
        size,m=struct.unpack_from("<II",b,q+32+2*j)
        check(palette.max()<n and 0<size<=65536-base and 1<=m<=8,"palette")
        sections.append((mats[mat],first,3*tri,base,size,palette))
        maximum=max(maximum,m)
        indices+=3*tri
        vertices+=size
        q+=56+2*j
    check(b[q:q+5]==b"\x02\x02\0\0\0" and ii(b,q+5)==indices and q+9+2*indices<=len(b),"indices")
    iv=np.frombuffer(b,dtype="<u2",offset=q+9,count=indices)
    k=8 if maximum>4 else 4
    candidates=[]
    for channels in range(1,5):
        stride=20+2*k+4*channels
        marker=struct.pack("<II",stride,vertices)
        j=b.find(marker,q+9+2*indices)
        if j>=36 and j+8+vertices*stride<=len(b) and ii(b,j-36)==channels and ii(b,j-28)==int(k==8):
            candidates.append((stride,j))
    check(len(candidates)==1,"vertices")
    stride,j=candidates[0]
    arr=np.frombuffer(b,dtype="u1",count=vertices*stride,offset=j+8).reshape(-1,stride)
    offset=8+2*k
    pos=arr[:,offset:offset+12].copy().view("<f4")
    uv=arr[:,offset+12:offset+16].copy().view("<f2").astype(float)
    normals=(arr[:,4:7].astype(float)-127.5)/127.5
    joints=arr[:,8:8+k]
    weights=arr[:,8+k:offset]
    check(np.isfinite(uv).all() and (abs(pos)<1000).all() and (weights.sum(1)==255).all(),"vertex data")
    skeleton,=[x[6:]+".uasset" for x in a.names if x.startswith("/Game/") and x.endswith("_Skeleton")]
    return skeleton,bones,parents,pose,sections,iv,pos,uv,normals,joints,weights


def geometry(source,form,*,weapons=()):
    key=form["itemId"]
    check(key in {f"n{i:02}" for i in range(8)}|{f"g{i:02}" for i in range(4)} and form["meshes"]==meshes(key),"costume")
    entries={}
    def read(path):
        entries[path]=source.rows[path][0]
        return source.read(path)
    batches=[]
    parts={}
    colors={}
    total=0
    for index,path in enumerate([*form["meshes"],*weapons]):
        held=index>=len(form["meshes"])
        target="head"
        sk,bones,parents,pose,sections,iv,pos,uv,normals,joints,weights=decode(read(path))
        if not held:
            names=Package(read(sk)).names
            check("Skeleton" in names and bones[0] in names and sk.startswith(path.rsplit("/",1)[0]+"/"),sk)
        if index==0:
            transforms=rest(pose,parents,matrices=True)
            world=transforms[:,:3,3]
            head=world[bones.index("head")]
            hands={s+"_":world[bones.index("hand_"+s)][[0,2,1]]*.01 for s in "LR"}
            body=bones
            check(set(ALIASES)<=set(body),"body skeleton")
            remap=[]
            for name,p in zip(bones,parents):
                remap.append(list(MAP).index(ALIASES[name]) if name in ALIASES else (remap[p] if p>=0 else 0))
        elif held:
            side="L" if path.lower().endswith("_l.uasset") else "R"
            target=side+"_hand"
            socket=transforms[body.index("weapon_"+side)]
            pos=pos@socket[:3,:3].T+socket[:3,3]
            normals=normals@socket[:3,:3].T
        else:
            pos=pos+head
        for mat,first,count,base,n,pal in sections:
            if "outline" in mat:continue
            textures=[x[6:]+".uasset" for x in Package(read(mat)).names
                      if x.startswith(("/Game/wep/" if held else "/Game/pl/")+key+"/") and x.endswith("_TEX")
                      and not x.endswith(("_normal_TEX","_par_TEX","_emi_TEX","_outline_TEX"))]
            tex,=textures
            label=tex.split("/")[-1].removesuffix("_TEX.uasset")
            check(colors.setdefault(label,tex)==tex,label)
            sl=slice(base,base+n)
            faces=iv[first:first+count].astype("<i4").reshape(-1,3)-base
            check(faces.min()>=0 and faces.max()<n and joints[sl].max()<len(pal),"section indices")
            parts.setdefault(label,[]).append(faces+total)
            if not index:
                ids=np.asarray(remap,dtype="u1")[pal[joints[sl]]]
                blend=weights[sl]/255.
                if blend.shape[1]>4:
                    # Multiple accessory joints may resolve to the same parent. Combine before reducing.
                    for a in range(1,8):
                        for b in range(a):
                            same=ids[:,a]==ids[:,b]
                            blend[same,b]+=blend[same,a]
                            blend[same,a]=0
                    order=np.argsort(-blend,axis=1,kind="stable")[:,:4]
                    ids=np.take_along_axis(ids,order,axis=1)
                    blend=np.take_along_axis(blend,order,axis=1)
                    blend/=blend.sum(axis=1,keepdims=True)
            else:
                ids=np.full((n,4),list(MAP).index(target),dtype="u1")
                blend=np.zeros((n,4))
                blend[:,0]=1
            batches.append((pos[sl][:,[0,2,1]]*.01,normals[sl][:,[0,2,1]],uv[sl],ids,blend))
            total+=n
        if index==len(form["meshes"])-1:body_colors=set(colors)
    expected={"acc00","body00","hair00","face00","face01"}
    if key=="g00":expected.update(("wing00","acc01"))
    check(body_colors==expected if key in ("n00","g00") else {"body00","hair00","face00"}<=body_colors,colors)
    images={k+"_c":texture(read(path)) for k,path in colors.items()}
    mesh=dict(zip(("vertices","normals","uv","joints","weights"),map(np.concatenate,zip(*batches))))
    mesh.update(parts={name:np.concatenate(f) for name,f in parts.items()},hands=hands)
    form.update(entries=list(entries.values()),vertices=total,triangles=sum(len(f) for f in mesh["parts"].values()),
                sourceBones=body,materials=list(parts),textures={k:list(v.size) for k,v in images.items()})
    return mesh,images


def bind(view,target,form):
    names=list(MAP)
    parents=[]
    rest=[]
    for key in names:
        parent,m=target["Character1_"+MAP[key]]
        parents.append(next((i for i,n in enumerate(names) if "Character1_"+MAP[n]==parent),-1))
        t=np.eye(4)
        t[:3,3]=m[:3,3]*[-1,1,1]
        rest.append(t)
    aliases=ALIASES
    # Keep the original silhouettes. Correct the reach of each hand and its fingers.
    xyz=view["vertices"].copy()
    ids=view["joints"]
    for side in ("L_","R_"):
        joint=names.index(side+"hand")
        hand=view["hands"][side]
        check(.35<abs(hand[0])<.85 and hand[1]>.8,"wrist")
        arm=[k for k,name in enumerate(names) if name.startswith(side) and name[2:].split("_")[0] not in ("leg","foot","toe")]
        influence=(np.isin(ids,arm)*view["weights"]).sum(1)*np.clip((abs(xyz[:,0])-.12)/(abs(hand[0])-.12),0,1)
        xyz+=influence[:,None]*(rest[joint][:3,3]-hand)
    # This marker suppresses the extra SvS hair accessories and processor attachments only.
    names.append("FourGO")
    parents.append(0)
    rest.append(rest[0])
    rig=dict(view,vertices=xyz,joints=ids,bones=names,parents=parents,rest=np.stack(rest),armOnly=True)
    spec,data,info=convert(rig,target)
    info.update(sourceToTarget={k:MAP[v] for k,v in aliases.items()})
    return spec,data,info
