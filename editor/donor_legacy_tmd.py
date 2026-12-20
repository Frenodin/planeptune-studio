"""TMD0/TMD2 models, CAT texture groups and LDS source slots."""
import re
import numpy as np
from PIL import Image
from action_u import directory,words
from classic_world import normals,png
from donor_legacy_model import check,link


def _slice(f,position,n):
    check(position>=0 and 0<=n<=96<<20,"TMD resource length")
    f.seek(position)
    raw=f.read(n)
    check(len(raw)==n,"TMD truncated resource")
    return raw


class _Atlas:
    def __init__(self,path,position,n,label):
        self.path,self.label=path,label
        with path.open("rb") as f:
            start,count,size=words(_slice(f,position,12),0,3)
            check(0<count<=4096 and 12+4*count==start<size==n and position+n<=path.stat().st_size,"LDS/GXT size")
            offsets=words(_slice(f,position+12,count*4),0,count)
        # Multiple indices can refer to the same DDS. Use the next distinct offset.
        runs=sorted(set(offsets)|{n-start})
        check(runs[-1]==n-start and n-start not in offsets,"LDS/GXT offsets")
        sizes={a:b-a for a,b in zip(runs,runs[1:])}
        self.slots=[(position+start+i,sizes[i]) for i in offsets]

    def read(self,slot,level=0,info=None):
        from donor_legacy_image import dds
        check(0<=slot<len(self.slots),"TMD texture slot")
        with self.path.open("rb") as f:
            raw=_slice(f,*self.slots[slot])
        check(raw.startswith(b"DDS "),"TMD texture payload")
        return dds(raw,level,info)


def _groups(f,members):
    """The CAT name section indexes all preceding sections in directory order."""
    if (11,0) not in members:return {}
    start,size=members[11,0]
    if size not in (16+32*(len(members)-1),16+96*(len(members)-1)):return {}
    data=_slice(f,start,size)
    n,_,width,extra=words(data,0,4)
    if n!=len(members)-1 or width!=32 or 16+(width+extra)*n!=size:return {}
    return {key:data[16+i*32:48+i*32].split(b"\0",1)[0].decode("cp932","replace")
            for i,key in enumerate(members) if i<n}


def _cat_group(f,members,ordinal,need):
    """Match duplicate names by occurrence. UI inserts extra texture-only groups."""
    groups=_groups(f,members)
    tag=groups.get((0,ordinal))
    if not tag:return ordinal
    def clean(s):
        return re.sub(r"_(MDL|TEX)$","",s)
    match={"SEARCHII":"SEARCH","QUEST_MENU_BASE":"QUEST_BG_LIST"}.get(tag,clean(tag))
    rank=sum(k==0 and i<ordinal and label==tag for (k,i),label in groups.items())
    choices=[]
    for (kind,i),label in groups.items():
        if kind!=1 or clean(label)!=match:continue
        pos,n=members[kind,i]
        if n>=12 and words(_slice(f,pos,12),4)[0]>=need:choices.append(i)
    if not choices:return tag
    return choices[min(rank,len(choices)-1)]


def _shared(source,tag):
    """MegaTagmension keeps selectable character portraits in a shared CAT."""
    key="ui/comtex.cat"
    try:path=source.path(key)
    except FileNotFoundError:return None
    with path.open("rb") as stream:
        members={(k,i):(at,n) for k,i,at,n in directory(stream,path.stat().st_size)}
        for (kind,i),label in _groups(stream,members).items():
            if kind==1 and label==tag:
                return _Atlas(path,*members[kind,i],key+"/texture#"+str(i))
    return None


def _load(source,archive,name):
    path=source.path(archive)
    if source.game==10 and archive.lower().endswith(".tmd2"):
        check(archive==name and 208<=path.stat().st_size<=96<<20,"TMD2 path")
        raw=path.read_bytes()
        atlas=None
        if words(raw,144)[0]:
            key=archive.replace("/tmd/","/tex/")[:-5]+".lds"
            other=source.path(key)
            atlas=_Atlas(other,0,other.stat().st_size,key)
        return raw,atlas
    check(archive.lower().endswith(".cat") and name.startswith(archive+"/"),"TMD CAT path")
    ordinal=int(name.rsplit("#",1)[1])
    ninja=source.game==10
    kind=int(name.rsplit("/",1)[1].split("#")[0]) if ninja else 0
    with path.open("rb") as stream:
        members={(k,i):(at,n) for k,i,at,n in directory(stream,path.stat().st_size,ninja=ninja)}
        raw=_slice(stream,*members[kind,ordinal])
        check(raw[:4]==b"tmd0" and len(raw)>=160,"TMD CAT entry")
        w=words(raw,0,40)
        if ninja:
            if kind==0 and archive in ("FxED/act_sample.cat","FxED/common.cat"):
                from donor_ninja_fx import external
                try:effect=external(source,archive[:-4])
                except FileNotFoundError:pass
                else:return raw,effect.images
            if not w[36]:return raw,None
            if kind==0:
                key=archive[:-4]+".lds"
                other=source.path(key)
                return raw,_Atlas(other,0,other.stat().st_size,key)
            check(kind==1 and ordinal>0,"TMD2 CAT group")
            group=ordinal-1
        else:
            check(w[19]<=4096 and w[18]+200*w[19]<=len(raw),"TMD0 materials")
            if not w[27]:return raw,None
            ids=[words(raw,w[18]+200*j+8)[0] for j in range(w[19])]
            need=max((k+1 for k in ids if k!=0xffffffff),default=0)
            if not need:return raw,None
            group=_cat_group(stream,members,ordinal,need)
            if isinstance(group,str):
                return raw,_shared(source,group) if source.game==9 and archive.startswith("ui/") else None
        label=archive+("/1#" if ninja else "/texture#")+str(group)
        return raw,_Atlas(path,*members[1,group],label)


def image(source,archive,name,index,slot,level,info):
    atlas=_load(source,archive,name)[1]
    check(atlas is not None,"TMD no texture packet")
    return atlas.read(slot,level,info)


def _geometry(raw,w,ninja,n,faces):
    if ninja:
        start=w[23]
        fmt=w[1]>>16
        if fmt in (0x2497,0x97,0x9f):
            step={0x2497:32,0x97:24,0x9f:32}[fmt]
            check(start+n*step<=(w[24] or len(raw))<=len(raw),"TMD2 CAT vertices")
            uv=np.ndarray((n,2),"<i2",raw,start+step-4,(step,2))/1024.
        else:
            check(w[10]==160 and start<w[24]<=len(raw),"TMD2 static data")
            step=(w[24]-start)//n&~3
            extra=fmt in (0x11b7,0x19b7)
            check((step==40 if extra else step in (36,44,52)) and w[24]-start-step*n<16,"TMD2 stride")
            p=24 if extra else 28 if w[1]&0x80000 else 20
            uv=np.ndarray((n,2),"<f4",raw,start+p,(step,4)).astype(float)
        noff=20 if w[10]==208 else 12
    else:
        start=w[25]
        last=max(w[26:33])+4
        step,rest=divmod(last-start,n)
        check(not rest and 16<=step<=36 and last<=len(raw),"TMD0 stride")
        def rel(field):
            if not w[field]:return 0
            offset=w[field]-start-(n-1)*step
            check(12<=offset<=step-4,"TMD0 field")
            return offset
        noff,tex=rel(26),rel(27)
        if tex:
            uv=np.ndarray((n,2),"<i2",raw,start+tex,(step,2))/1024.
            uv[:,1]+=1
        else:uv=np.zeros((n,2))
    xyz=np.ndarray((n,3),"<f4",raw,start,(step,4)).astype(float)
    if not ninja:xyz*=.01
    if noff:
        norm=np.ndarray((n,3),"u1",raw,start+noff,(step,1))/127.5-1
        bad=np.abs(np.linalg.norm(norm,axis=1)-1)>.05
        if bad.any():norm[bad]=normals(xyz,faces)[bad]
    else:norm=normals(xyz,faces)
    return dict(vertices=xyz,uv=uv,normals=norm)


def _draws(raw,w,ninja,*,effect=False):
    n=w[39] if ninja else w[24]
    triangles=w[35] if ninja else w[23]
    total=w[34] if ninja else w[21]
    start,count=(w[13],w[29]) if ninja else (w[12],w[13])
    check(0<n<=2_000_000 and 0<triangles<=3_000_000 and 0<total<=4096 and 0<count<65536,"TMD counts")
    dtype="<u4" if ninja and w[1]&0x8000000 else "<u2"
    faces=np.frombuffer(raw,dtype,triangles*3,w[19] if ninja else w[22]).reshape(-1,3)
    check(faces.max()<n,"TMD index")
    if ninja:
        check(0<w[30]<=4096 and w[38]<=65536,"TMD2 materials")
        mats=np.frombuffer(raw,"<u2",w[30]*10,w[14]).reshape(-1,10)
        slots=np.frombuffer(raw,"<u2",w[38]*6,w[22]).reshape(-1,6)
    parts={}
    bindings={}
    current=None
    seen=set()
    covered=0
    for cmd in np.frombuffer(raw,"<u2",count,start).tolist():
        op,j=divmod(cmd,4096)
        if op==1:current=None
        elif ninja and op in (5,6):
            check(j<len(mats),"TMD2 material")
            first,num=map(int,mats[j,4:6])
            # FxED's dynamic Mat passes expose an input but no LDS array.
            if first==0 and (op==5 and num==1 or effect) and w[10]==160 and not w[36] and not w[38]:
                num=0
            check(not num or first+num<=len(slots),"TMD2 texture slots")
            valid=tuple(dict.fromkeys(int(q) for q in slots[first:first+num,2] if q!=65535))
            check(all(q<w[36] for q in valid),"TMD2 slot index")
            tag=raw[w[14]+j*20+4:w[14]+j*20+8].rstrip(b"\0").decode("ascii","replace")
            current=j
            bindings[j]=(tag,valid)
        elif not ninja and op==2:
            check(j<w[19],"TMD0 material")
            slot,=words(raw,w[18]+j*200+8)
            current=j
            bindings[j]=("TMD0",() if slot==0xffffffff or not w[27] else (slot,))
        elif op==3:
            check(current is not None and j<total and j not in seen,"TMD draw")
            num,first=words(raw,(w[18] if ninja else w[20])+8*j,2)
            if not ninja:num&=65535
            check(num and first+num<=triangles,"TMD draw range")
            parts.setdefault(current,[]).append(faces[first:first+num])
            seen.add(j)
            covered+=num
        else:check(op==4 and not ninja and j<w[17],"TMD command")
    check(len(seen)==total and covered==triangles,"TMD draw coverage")
    return n,faces,{k:np.concatenate(f) for k,f in parts.items()},bindings

def scene(source,archive,name,index,render,*,world=False):
    from donor_model import pack
    raw,atlas=_load(source,archive,name)
    ninja=source.game==10
    check(raw.startswith(b"tmd0"),"TMD signature")
    w=words(raw,0,40)
    n,faces,parts,materials=_draws(raw,w,ninja)
    if ninja and atlas and archive in ("FxED/act_sample.cat","FxED/common.cat"):
        # FBIN selects the LDS layer at draw time. Retain any static fallback too.
        effect=getattr(source,"_legacy_fx_external",None)
        if effect is not None and effect.archive==archive:
            slots=effect.slots(int(name.rsplit("#",1)[1]))
            materials={i:(tag,tuple(dict.fromkeys((*slots,*local))))
                       for i,(tag,local) in materials.items()}
    portrait=ninja and name.startswith("adv/mdl/tmd/M2_cha")
    native=ninja and archive.lower().endswith(".tmd2") and w[10]==208
    layers=[]
    if native and (render or portrait):
        from ninja_mesh import decode,portrait_draws
        view=decode(raw,preview=True)
        if portrait:
            _,draws=portrait_draws(raw,view,name.endswith(("_mouth.tmd2","_mouse.tmd2")))
            first=next(iter(materials.values()))
            check(all(m[1]==first[1] for m in materials.values()),"TMD2 portrait atlas")
            layers=[j for j,_ in draws]
            parts={i:f for i,(_,f) in enumerate(draws)}
            materials=dict.fromkeys(parts,first)
    elif render:view=_geometry(raw,w,ninja,n,faces)
    rows=[]
    mappings={}
    images={}
    references=[]
    for part,batch in parts.items():
        tag,slots=materials[part]
        refs=[]
        entries=slots
        if slots and atlas and atlas.label.startswith("ui/comtex.cat/"):
            # The material chooses a default portrait. Preserve the alternatives
            # as inspectable references without decoding them for the model.
            entries=tuple(dict.fromkeys((*slots,*range(len(atlas.slots)))))
        for slot in entries:
            if atlas is None:continue
            check(slot<len(atlas.slots),"TMD missing texture")
            refs.append(link(source.game,archive,name,index,slot,"reference" if refs else "colour",
                        atlas.label+"/"+str(slot)))
        label=f"{tag} [{part}]"
        if slots and not refs:label+=" · dynamic"
        rows.append(dict(name=label,triangles=len(batch),images=[r["path"] for r in refs]))
        if not render:continue
        texture=slots[0] if refs else -1
        if texture not in images:
            if refs:
                im=atlas.read(texture)
                images[texture]=png(im,limit=3072 if portrait else 1024)
            else:
                # The Lambert and dynamic UI passes do not own an image.
                images[texture]=png(Image.new("RGB",(2,2),(210,210,210)))
        mappings[part]=texture
        references.append((label,refs))
    if not render:
        if not ninja:
            for slot in sorted(set(materials)-set(parts)):
                tag,entries=materials[slot]
                images=[link(source.game,archive,name,index,i,"reference")["path"]
                        for i in entries if atlas and i<len(atlas.slots)]
                rows.append(dict(name=f"{tag} [{slot}]",triangles=0,images=images))
        return rows
    view["parts"]=parts
    if world:
        labels={i:(atlas.label if atlas else name)+f"/{i}.png" for i in images}
        return [(name,view,{k:labels[v] for k,v in mappings.items()})],{labels[k]:v for k,v in images.items()}
    scene=pack([(name,view,mappings)],images)
    for i,(part,(tag,refs)) in enumerate(zip(scene["meshes"][0]["parts"],references)):
        part.update(sourcePart=tag,sourceMaps=refs)
        if layers:part["portraitLayer"]=layers[i]
    return scene
