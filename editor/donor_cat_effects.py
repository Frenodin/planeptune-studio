"""IBMB v65 particle hierarchies. All addresses are relative to the selected CAT member."""
import struct
import numpy as np
from action_u import words
from donor_legacy_model import check,_identity
from donor_structured import fields,record
from donor_cat_model import _bank
from editor_text import tr


# Node offsets point into a separate payload after the string pool. A key
# holds one mode, two tangents and one value per component, then a common t/T.
STRIDE={0:704,2:2128,3:1840,6:1904,7:1856,9:144,10:224,11:224,12:176,13:112,14:208}
VECTOR={0:(568,600,616,632,680),2:(1432,1448,1464,1496,1512,1736,1752,1768,1784,2112),
        3:(1336,1368,1384,1400,1416,1640),6:(1400,1416,1432,1448,1464,1480,1496,1512,1560,1704),
        7:(1440,1632,1648)}
SCALAR={0:(288,),2:(648,),3:(552,),6:(616,),7:(616,648),12:(120,)}
ATLAS={2:(1912,1928),3:(1768,1784),6:(1832,1848),7:(1776,1792)}
NULL=0xffffffff


def _nodes(raw,h):
    stack=[]
    p=96
    index=0
    while p<h[22]:
        typ,size,count,res,repeat,_,slot,hi=words(raw,p,8)
        check(size==STRIDE.get(typ) and p+size<=h[22] and count==repeat<=4096 and
              not res and (not count or not hi) and index<4096,"IBMB node")
        check(index==0 or stack,"IBMB tree")
        parent=stack.pop() if stack else None
        check(len(stack)+count<=4096,"IBMB children")
        stack.extend([index]*count)
        yield index,parent,p,typ,count
        p+=size
        index+=1
    check(index and p==h[22] and not stack,"IBMB hierarchy")


def _header(raw):
    h=words(raw,0,24)
    check(raw[:4]==b"IBMB" and h[1:4]==(0x01030101,65,0) and
          800<=h[22]<h[23]<len(raw)<=8<<20 and sum(h[4:7])<=4096 and
          16<=len(raw)-h[23]-h[16]<32,"IBMB header")
    return h


def _resources(raw,h):
    start,base=h[22:24]
    data={}
    p=h[16]-8*sum(h[4:7])
    check(p>=0,"IBMB references")
    for group in range(3):
        count=h[4+group]
        check(h[8+group]==(p if count else NULL),"IBMB pointer table")
        for i in range(count):
            offset,zero=words(raw,base+p,2)
            end=raw.find(b"\0",start+offset,base)
            check(start+offset<end and not zero,"IBMB name")
            name=raw[start+offset:end].decode("cp932")
            # A string may name both a model and its texture in one effect.
            check((offset,group) not in data,"IBMB duplicate group")
            data[offset,group]=(group,name,base+p,i)
            p+=8
    return data


def _blocks(raw,h,nodes):
    blocks=[]
    start=h[23]
    end=start+h[16]-8*sum(h[4:7])
    for i,parent,p,kind,count in nodes:
        if count:
            off=words(raw,p+24)[0]
            blocks.append((start+off,count*8,i,24,count,"Children"))
        for table,storage,width in ((VECTOR,"Vector",52),(SCALAR,"Scalar",20),(ATLAS,"UV",20)):
            for at in table.get(kind,()):
                n,extra,offset,hi=words(raw,p+at-8,4)
                if storage=="UV":
                    n>>=16
                    if hi:continue
                if not n:continue
                check(n<=65536 and not hi,"IBMB channel count")
                blocks.append((start+offset,n*width,i,at,n,storage))
    pos=start
    for p,size,i,at,count,storage in sorted(blocks):
        check(p==pos and p+size<=end,"IBMB payload")
        pos=p+size
        if storage!="Children":yield p,i,at,count,storage
    check(pos==end,"IBMB coverage")


def _keys(raw,p,n,storage):
    width=3 if storage=="Vector" else 1
    sample=np.frombuffer(raw,"<f4",n*(4*width+1),p).reshape(n,-1)
    mode=sample[:,:width].view("<u4")
    time=sample[:,-1]
    check(np.isfinite(sample[:,width:]).all() and (mode<=3).all() and
          (time[1:]>=time[:-1]).all() and time[0]>=0 and time[-1]<=1,"IBMB keys")
    return mode,sample[:,width:2*width],sample[:,2*width:3*width],sample[:,3*width:-1],time


def has_motion(raw):
    if not raw.startswith(b"IBMB"):return False
    h=_header(raw)
    for _,_,p,kind,_ in _nodes(raw,h):
        for table in (VECTOR,SCALAR):
            if any(words(raw,p+off-8)[0] for off in table.get(kind,())):return True
    return False


def _target(bank,ref):
    group,key,_,_=ref
    if group==1:
        check(key in bank.models,"IBMB model")
        return "Model",bank.models[key].name,None
    check(key in bank.textures,"IBMB texture")
    owner,slot=bank.texture(key)
    return "BR_IMAGE",owner.atlas.label,bank.textures[key]


def _refs(raw,node,names):
    i,parent,p,kind,count=node
    if kind in (2,3,6,7):
        for off in (64,80):
            ptr=words(raw,p+off)[0]
            if ptr==NULL:continue
            group=1 if kind==6 and off==64 else 0
            check((ptr,group) in names,"IBMB resource")
            yield names[ptr,group]


def inspect(raw,base,bank,entry):
    h=_header(raw)
    names=_resources(raw,h)
    nodes=list(_nodes(raw,h))
    yield record(entry.title,"IBMB",base,entry.note,fields(dict(version=h[2],id=entry.title,
                 textures=h[4],models=h[5],maps=h[6],nodes=len(nodes),
                 duration=None if h[18]==NULL else h[18],flags=h[19],pool=base+h[22],payload=base+h[23])))
    for group,key,p,i in names.values():
        tag,link,slot=_target(bank,(group,key,p,i))
        yield record(i if slot is None else slot,tag,base+p,key,
                     fields(dict(group=("Texture","Model","Map")[group],ordinal=i,path=link,slot=slot)),link)
    for node in nodes:
        i,parent,p,kind,count=node
        refs=list(_refs(raw,node,names))
        link=_target(bank,refs[0])[1] if refs else None
        title=" + ".join(r[1] for r in refs) or entry.title
        # The resource table above owns the direct per-slot image action.
        yield record(i,"Node",base+p,title,fields(dict(node=i,type=kind,parent=parent,children=count,
                     bytes=STRIDE[kind],resources=[r[1]for r in refs])),link)
    for p,i,at,n,storage in _blocks(raw,h,nodes):
        title=f"{entry.title} · {i} +0x{at:X}"
        if storage=="UV":
            rows=[]
            for j in range(n):
                frames,*rect=struct.unpack_from("<I4f",raw,p+20*j)
                check(np.isfinite(rect).all(),"IBMB tile")
                rows.append(dict(frames=frames,uv=rect[:2],extent=rect[2:]))
            info=dict(node=i,offset=at,tiles=rows)
        else:
            mode,left,right,values,t=_keys(raw,p,n,storage)
            info=dict(node=i,offset=at,time=t.tolist(),values=values.tolist(),mode=mode.tolist(),
                      tangentA=left.tolist(),tangentB=right.tolist())
        yield record(f"{i}.{at}",storage,base+p,title,fields(info))


def describe(source,archive,name,index,member=None):
    """The graph follows native t/T. Table mode and tangent data remain lossless."""
    from donor_legacy_motion import _channel
    _identity(source,archive,name,index)
    bank=_bank(source,archive)
    entry=bank.entries[name]
    raw=bank.read(entry)
    h=_header(raw)
    nodes=list(_nodes(raw,h))
    names=_resources(raw,h)
    name=entry.title
    check(member in (None,name),"IBMB selection")
    positions=np.linspace(0,1,1001)
    channels=[]
    for p,i,at,n,storage in _blocks(raw,h,nodes):
        if storage=="UV":continue
        mode,left,right,v,t=_keys(raw,p,n,storage)
        text=" + ".join(r[1] for r in _refs(raw,nodes[i],names))
        title=f"{text} [{i}] +0x{at:X}".strip()
        values=np.stack([np.interp(positions,t,column) for column in v.T],axis=1)
        row=_channel(i,title,12,p,t,v,values)
        row["storage"]=tr("IBMB · t/T · линейное соединение исходных ключей",
                          "IBMB · t/T · linear display between source keys")
        channels.append(row)
    check(channels and sum(len(r["values"])+len(r["keys"]) for r in channels)<28<<20,"IBMB curves")
    return dict(member=name,members=[name],coordinates="IBMB · t/T = 0…1",normalizedTime=True,
                tracks=len(nodes),frames=len(positions),seconds=1.,step=.001,channels=channels,
                skeleton=entry.note,model=None)
