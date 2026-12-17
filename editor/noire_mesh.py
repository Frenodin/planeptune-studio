"""Hyperdevotion PC · skinned MDL plus the Lost Purple processor pieces."""
import io
import struct
import numpy as np
from noire import check, words, directory
from rebirth_rig import MAP,convert


def read_model(source,path,form):
    data=source.read(path)
    i,name,pos,n,z=next(directory(io.BytesIO(data),len(data)))
    expected=path.split("/")[-1][:-4]+"_mod.mdl"
    if path=="Model/Weapon/w004c_02.pck":expected="w004c_01_mod.mdl"
    check(not z and name.lstrip("\\")==expected,path)
    form.setdefault("entries",[]).append(dict(archive=path,entry=name,index=i,offset=pos,bytes=n))
    from noire_mdl import tables
    return tables(data[pos:pos+n])


def entries(raw,limit):
    count=words(raw,12)[0]
    check(1<=count<=limit,"count")
    offsets=[12+off for off in words(raw,16,count)]+[len(raw)]
    for left,right in zip(offsets,offsets[1:]):
        check(16+4*count<=left<right<=len(raw),"MDL range")
        yield raw[left:right]


def color(raw):
    from PIL import Image
    fmt,size,w,h=words(raw,76,4)
    codec={0x17009000:1,0x16009000:1,0x15009000:1,0x18009000:1,0x2500a000:3,0x2600a000:3,0x2700a000:3}.get(fmt)
    check(codec and w in (64,128,256,512,1024) and h in (64,128,256,512,1024),"BC format")
    level=w*h//(2 if codec==1 else 1)
    check(level<=size==len(raw)-92,"BC pixels")
    return Image.frombytes("RGBA",(w,h),raw[92:92+level],"bcn",codec)


def skeleton(t,hdd):
    b=t["Node"]
    n=words(b,12)[0]
    check(4<=n<=192 and 20+n*196<=len(b),"Node")
    names=[]
    rest=[]
    links=[]
    for i in range(n):
        pos=20+i*196
        names.append(b[pos:pos+48].split(b"\0")[0].decode("ascii"))
        links.append(struct.unpack_from("<ii",b,pos+52))
        inv=np.frombuffer(b,dtype="<f4",count=16,offset=pos+132).reshape(4,4).T
        check(np.isfinite(inv).all() and np.allclose(inv[3],[0,0,0,1]) and .5<abs(np.linalg.det(inv))<2,"bind pose")
        rest.append(np.linalg.inv(inv.astype(float))[:3,3])
    # Vio carries a second independent skeleton for the zombie.
    names=[f"attachment_{i}_{name}" if name in names[:i] else name for i,name in enumerate(names)]
    check(len(set(names))==n and "root" in names,"rig")
    parents={}
    def visit(i,p):
        while i!=-1:
            check(0<=i<n and i not in parents and p<i,"hierarchy")
            parents[i]=p
            visit(links[i][0],i)
            i=links[i][1]
    visit(0,-1)
    check(len(parents)==n,"unreachable node")
    ctrl=t["Controll"]
    total=words(ctrl,12)[0]
    check(0<total<=16 and 16+3812*total==len(ctrl),"Controll")
    palettes=[]
    for i in range(total):
        pos=16+3812*i
        size=words(ctrl,pos)[0]
        check(0<size<=56,"joint count")
        palette=np.array(words(ctrl,pos+4,size))
        check(palette.max()<n,"joint palette")
        palettes.append(palette)
    return names,np.stack(rest),parents,palettes


def decode(raw,palette):
    flag,n,count=words(raw,0,3)
    check(flag in ((0,16) if palette is None else (4,20)) and 0<n<=65536 and 0<count<=600000 and count%3==0,"mesh")
    ix=20+36*n+8
    end=ix+count*2
    check(end<=len(raw),"MDL indices")
    verts=np.frombuffer(raw,"<f4",9*n,20).reshape(n,9)
    xyz=verts[:,:3].astype(float)
    uv=verts[:,7:9].astype(float)
    normal=verts[:,3:6].astype(float)
    faces=np.frombuffer(raw,"<u2",count,ix).reshape(-1,3).astype("<i4")
    check(faces.max()<n and np.isfinite(xyz).all() and np.isfinite(uv).all(),"vertex data")
    bad=~np.isfinite(normal).all(axis=1)|(np.abs(np.linalg.norm(normal,axis=1)-1)>.001)
    if bad.any():
        a,b,c=xyz[faces].transpose(1,0,2)
        v=np.cross(b-a,c-a)
        normal[bad]=0
        for column in faces.T:np.add.at(normal,column,v)
        norm=np.linalg.norm(normal,axis=1,keepdims=True)
        normal=np.where(norm>1.e-10,normal/np.maximum(norm,1.e-10),[0,1,0])
    joints=np.zeros((n,4),dtype="u1")
    weights=np.zeros((n,4))
    if palette is not None:
        end=(end+3)&~3
        check(end+8+n*20==len(raw),"weights")
        data=np.frombuffer(raw,dtype=[("j","u1",4),("w","<f4",4)],count=n,offset=end+8)
        weights=data["w"].astype(float)
        check(np.all(weights>=0) and np.allclose(weights.sum(1),1,atol=.0005) and data["j"].max()<len(palette),"influence")
        weights/=weights.sum(1,keepdims=True)
        joints=palette[data["j"]].astype("u1")
    else:
        check(len(raw)-end in (0,2),"rigid part")
        weights[:,0]=1
    return dict(vertices=xyz,uv=uv,normals=normal,joints=joints,weights=weights),faces


def geometry(source,form,*,weapon=None):
    from noire_mdl import color_index
    t=read_model(source,form["mesh"],form)
    names,rest,parents,palette=skeleton(t,6<=form["modelId"]<=9)
    batches=[]
    parts={}
    images={}
    def add(label,model,piece=None,draw=0):
        rigid=piece is not None
        index=draw if rigid else len(batches)
        node,mesh,material,group=words(model["DrawList"],16+116*index,4)
        tex_index=color_index(model,material)
        check(tex_index is not None,"MDL color")
        raw=list(entries(model["Mesh"],32))[mesh]
        data,f=decode(raw,None if rigid or group==0xffffffff else palette[group])
        textures=list(entries(model["Texture"],64))
        tex=textures[tex_index]
        if not rigid:
            tag=tex[:48].partition(b"\0")[0].lower()
            label=next((k for k in ("body","hair","face") if (k+"_c_tex").encode() in tag),label)
            if label in parts:label+=str(index)
        images[label+"_c"]=color(tex)
        if piece=="weapon":
            bone=names.index("R_weapon")
            inv=np.frombuffer(t["Node"],dtype="<f4",count=16,offset=20+196*bone+132).reshape(4,4).T
            rotation=np.linalg.inv(inv.astype(float))[:3,:3]
            data["vertices"]=data["vertices"]@rotation.T+rest[bone]
            data["normals"]=data["normals"]@rotation.T
            data["joints"][:,0]=bone
        elif rigid:
            # H and boots are relative to the neck and feet, paired pieces use equip locators.
            letter=piece[0]
            side=piece[-1]
            slot={"S":"02","W":"03","B":"04"}.get(letter)
            anchor=f"EQUIP_{slot}_{side}_G" if slot else ("Neck" if letter=="H" else side+"_foot")
            bone={"S":side+"_elbow","W":"root","B":"Spine"}.get(letter,anchor)
            data["vertices"]+=rest[names.index(anchor)]
            data["joints"][:,0]=names.index(bone)
            form["equipment"][piece].update(anchor=anchor,bone=bone)
        parts[label]=f+sum(len(v["vertices"]) for v in batches)
        batches.append(data)
    for j in range(words(t["DrawList"],12)[0]):add(f"part{j}",t)
    for piece,ref in form["equipment"].items():
        add("proc"+piece,read_model(source,ref["archive"],form),piece)
    if weapon:
        model=read_model(source,weapon,form)
        for j in range(words(model["DrawList"],12)[0]):
            add(f"weapon{j}",model,"weapon",j)
    view={key:np.concatenate([item[key] for item in batches]) for key in batches[0]}
    view.update(parts=parts,bones=names,bind=rest,parents=parents)
    form.update(vertices=len(view["vertices"]),triangles=sum(len(f) for f in parts.values()),
                sourceBones=names,materials=list(parts),textures={k:list(v.size) for k,v in images.items()})
    return view,images


def boss_links(names):
    """Match the two distinct nonstandard rigs by their actual branches."""
    if "T_head" in names:
        links={"T_spine_1":"spine_01","T_spine_2":"spine_02","T_head":"head",
               "F_spine":"spine_01","F_head":"head"}
        for side in "LR":
            links["T_shoulder_"+side]=side+"_shoulder"
            for pair in ("a","b"):
                for src,dst in (("T","arm"),("T","elbow"),("T","hand"),
                                ("B","leg"),("B","knee"),("B","foot")):
                    key={"leg":"leg_01","knee":"leg_02","foot":"foot_01"}.get(dst,dst)
                    links[f"{src}_{pair}_{dst}_{side}"]=side+"_"+key
    elif "head" in names:
        links={"spine_01":"spine_02","head":"head"}
        for side in ("L_","R_"):
            for name in ("shoulder","arm_01","elbow","hand","leg_01","leg_02","foot_01"):
                links[side+name]=side+("arm" if name=="arm_01" else name)
    else:
        raise ValueError("Unsupported SD skeleton")
    check(set(links)<=set(names),"incomplete SD chains")
    return {k:MAP[v] for k,v in links.items()}


def bind_boss(view,target,scale,bones,parents,rest):
    # Use the actual pivot for each joint. Both pairs of limbs receive SvS
    # rotations independently, so their weights and separation are preserved.
    names=view["bones"]
    links=boss_links(names)
    xyz=view["vertices"].copy()/scale
    floor=xyz[:,1].min()
    xyz[:,1]-=floor
    dest=[]
    for i,name in enumerate(names):
        driver=links.get(name)
        p=view["parents"][i]
        parents.append(dest[p] if p>=0 else bones.index("root"))
        dest.append(len(bones))
        bones.append("NoireSD" if i==0 else f"SDLink_{driver}__{name}" if driver else "SD_"+name)
        frame=np.eye(4)
        frame[:3,3]=view["bind"][i]/scale
        frame[1,3]-=floor
        if driver:
            flip=np.diag([-1.,1.,1.])
            frame[:3,:3]=flip@target["Character1_"+driver][1][:3,:3]@flip
        rest.append(frame)
    check(len(bones)==len(set(bones)) and len(bones)<256,"SD boss bones")
    rig=dict(view,bones=bones,vertices=xyz,joints=np.array(dest,dtype="u1")[view["joints"]],
             rest=np.stack(rest),parents=parents,armOnly=True)
    spec,data,info=convert(rig,target)
    info.update(sourceToTarget=links,rootOnly=False,displayHeight=info["height"]*scale)
    return spec,data,info


def bind(view,target,form):
    """Fit the short SD limbs to Character1 while keeping head and hair together."""
    scale=.49 if 6<=form["modelId"]<=9 else .55
    form["scale"]=scale
    names=view["bones"]
    positions=view["bind"]
    aliases={"root":"root","Spine":"spine_02","Neck":"head"}
    for side in ("R_","L_"):
        for key,dst in (("shoulder_sub","shoulder"),("arm","arm"),("elbow","elbow"),
                        ("hand","hand"),("finger","hand"),("leg_01","leg_01"),
                        ("leg_02","leg_02"),("foot","foot_01")):
            aliases[side+key]=side+dst
    auxiliary="Neck" not in names
    if auxiliary:
        scale=form["scale"]=float(np.ptp(view["vertices"][:,1])/1.65)
        check(.01<scale<20,"boss bounds")
    bones=list(MAP)
    parents=[]
    rest=[]
    def anchor(name):
        return target["Character1_"+MAP[name]][1][:3,3]*[-1.,1.,1.]
    for name in bones:
        p=target["Character1_"+MAP[name]][0]
        parents.append(next((i for i,k in enumerate(bones) if "Character1_"+MAP[k]==p),-1))
        m=np.eye(4)
        m[:3,3]=anchor(name)
        rest.append(m)
    check(all(0<=p<i for i,p in enumerate(parents) if i),"SvS parent order")
    if auxiliary:
        # Keep the parent in its actual world basis to avoid rotating the entire branch.
        flip=np.diag([-1.,1.,1.,1.])
        rest[0]=flip@target["Character1_Hips"][1]@flip
        return bind_boss(view,target,scale,bones,parents,rest)
    # Keep the physical sockets and unanimated SD hair/skirt branches under their own parent.
    dest=[]
    for i,name in enumerate(names):
        if name in aliases:
            dest.append(bones.index(aliases[name]))
            continue
        p=view["parents"][i]
        j=dest[p] if p>=0 else 0
        m=rest[j].copy()
        if p>=0:m[:3,3]+=(positions[i]-positions[p])/scale
        dest.append(len(bones))
        bones.append("NoireSD" if i==0 else "SD_"+name)
        parents.append(j)
        rest.append(m)
    check(len(bones)==len(set(bones)) and len(bones)<256,"SD bones")
    xyz=view["vertices"].copy()
    y=xyz[:,1].copy()
    hip,hand,head=[positions[names.index(k),1] for k in ("root","L_hand","Neck")]
    y0,y1,y2=[anchor(k)[1] for k in ("root","L_hand","head")]
    xyz/=scale
    xyz[:,1]=np.where(y>=head,y2+(y-head)/scale,np.interp(y,[0,hip,hand,head],[0,y0,y1,y2]))
    # Hair tips extend below the shoulders but belong to the head, not the waist.
    for key in ("hair","face","procH"):
        if key in view["parts"]:
            ix=np.unique(view["parts"][key])
            xyz[ix,1]=y2+(y[ix]-head)/scale
    for side in ("L_","R_"):
        chain=[side+k for k in ("shoulder_sub","arm","elbow","hand")]
        mask=np.isin(view["joints"],[names.index(k) for k in chain+[side+"finger"]])
        amount=(mask*view["weights"]).sum(axis=1)
        source=[abs(positions[names.index(k),0])/scale for k in chain]
        goals=[abs(anchor(aliases[k])[0]) for k in chain]
        delta=np.interp(abs(xyz[:,0]),[0]+source,[0]+[b-a for a,b in zip(source,goals)])
        xyz[:,0]+=np.sign(xyz[:,0])*delta*amount
    rig=dict(view,bones=bones,vertices=xyz,joints=np.array(dest,dtype="u1")[view["joints"]],
             rest=np.stack(rest),parents=parents,armOnly=True)
    spec,data,info=convert(rig,target)
    info.update(sourceToTarget={k:MAP[v] for k,v in aliases.items()},displayHeight=info["height"]*scale)
    return spec,data,info

