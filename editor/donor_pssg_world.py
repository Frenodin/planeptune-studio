"""PS3 map projects: combine native PSSG draw layers and preserve original locators."""
from collections import defaultdict
import math
import re
import numpy as np
from classic_world import cell,png
from donor_legacy_layout import layout,add
from donor_legacy_pssg import scene
from donor_legacy_world import row
from donor_world import check
from ps3_mesh import tree
from world_collision import collider


_EDIT=r"Edit/\d{2}/(?:(?:Init|Edit)3D\.h|main\.stcm2)"
_TEX=r"Tex\d*\.PSSG"
_ROOM=re.compile(r"3D/Dungeon/(\d{4})/(\d{4})/(?:((?:newModel|Model0\d\d|odel|最適化前/Model|Model)\d*)\.PSSG|Collision\.PSSG|"+_TEX+")")
_FIELD=re.compile(r"3D/(Dungeon|Battle)/(\d{4})/("+_EDIT+"|"+_TEX+r"|(?:Bg/)?(?:Model\d*|Tex)\.PSSG)")
_WORLD=re.compile(r"3D/World/(\d{4})/(?:(?:Model|Locator)\.PSSG|"+_TEX+")")
_GUIDE=re.compile(r"3D/Dungeon/Guide/(\d{4})/Tex\.PSSG")
_BG=re.compile(r"3D/Bg/Dungeon/(?:Model|Tex)\.PSSG")


def _target(path):
    if match:=_ROOM.fullmatch(path):
        zone,room,model=match.groups()
        # Separate the older pre-optimisation export and the duplicate
        # three-digit Model001..003 set from Model01..03.
        prefix=next((k for k,label in (("1","new"),("2","Model00"),("3","odel"),("4","最適化前/"))
                     if model and model.startswith(label)),"")
        return zone,prefix+room
    if match:=_FIELD.fullmatch(path):
        family,zone,filename=match.groups()
        if family=="Battle":return "300",zone
        return zone,"9999" if filename.startswith("Bg/") else None
    if match:=_WORLD.fullmatch(path):
        region=match[1]
        country=int(region[:2]) or int(region[2:])
        return f"2{country:02}",region
    if match:=_GUIDE.fullmatch(path):return "40"+match[1][:2],match[1]
    if _BG.fullmatch(path):return "500","001"


def catalog(source,rows):
    return {name:(arc,number) for name,arc,number in rows
            if re.fullmatch(r".+#\d+",name) and _target(name.rsplit("#",1)[0])}


def _nodes(node,parent):
    tag,info,_,children=node
    matrix=parent
    for kind,_,raw,_ in children:
        if kind=="TRANSFORM":
            check(len(raw)==64,"PSSG map transform")
            matrix=parent@np.frombuffer(raw,">f4").reshape(4,4).T
    if tag=="NODE":
        check(np.isfinite(matrix).all(),"PSSG marker matrix")
        yield info["id"],matrix
    for child in children:
        if child[0] in ("NODE","RENDERNODE","ROOTNODE"):yield from _nodes(child,matrix)


def _locators(data,name,nodes):
    for root in nodes["ROOTNODE"]:
        for label,matrix in _nodes(root,np.eye(4)):
            fields=dict(source=name,transform=matrix.tolist())
            add(data,14,len(data["entries"]),label,matrix[:3,3],
                yaw=math.degrees(math.atan2(matrix[0,2],matrix[2,2])),tag="NODE",fields=fields)


def _physical(data,name,objects):
    for _,view,maps in objects:
        v,f=view["vertices"],view["parts"]["main"]
        tag=maps["main"]
        if tag.lower().endswith("_exit"):
            # A door trigger covers a rectangular patch, not a blocking wall.
            used=v[np.unique(f)]
            lo,hi=used.min(0),used.max(0)
            fields=dict(source=name,bounds=[lo.tolist(),hi.tolist()],triangles=len(f))
            add(data,14,len(data["entries"]),tag,(hi+lo)/2,tag="exit",fields=fields)
        else:
            yield collider(v,f)


def _title(meta,key,ru,en):
    meta.update(titleRu=f"{key} · {ru}",titleEn=f"{key} · {en}",_noVisualCollision=True)


def _guide(source,name,key):
    from donor_legacy_image import pssg
    path=name.rsplit("#",1)[0]
    objects,images,meta=cell(source,path)
    image,=tree(source.read("object",path))["TEXTURE"]
    label=image[1]["id"]
    picture=pssg(image)
    w,h=np.asarray(picture.size)/32
    v=np.array([[-w,0,h],[w,0,h],[-w,0,-h],[w,0,-h]])
    f=np.array([[0,1,2],[2,1,3]])
    view=dict(vertices=v,uv=np.array([[0,1],[1,1],[0,0],[1,0]]),
              normals=np.tile([0.,1.,0.],(4,1)),parts={0:f})
    objects.append((name,view,{0:label}))
    images[label]=png(picture)
    _title(meta,key,"Схема подземелья","Dungeon guide")
    return objects,images,meta


def _scene(source,table,key,paths,cache):
    objects,images,meta=cell(source,paths[0])
    data=layout(int(key),paths[0])
    meta["sourceFiles"]=paths
    for name in paths:
        arc,number=table[name]
        path=name.rsplit("#",1)[0]
        nodes=tree(source.read("object",path))
        _locators(data,name,nodes)
        if not nodes["DATABLOCK"]:
            if nodes["RENDERDATASOURCE"]:meta.setdefault("indexOnly",[]).append(name)
            continue
        parts,maps=scene(source,arc,name,number,True,asset=("object",path,nodes),world=True,cache=cache)
        if path.endswith("/Collision.PSSG"):
            meta["_colliders"]=dict(ground=list(_physical(data,name,parts)))
        else:
            objects.extend((path+"/"+label,view,refs) for label,view,refs in parts)
            images.update(maps)
    check(objects,"PSSG map geometry")
    if data["entries"]:meta["_logic"]=[data]
    if path.startswith("3D/Battle/"):_title(meta,key,"Арена","Battle")
    elif path.startswith("3D/World/"):
        if key.startswith("00"):_title(meta,key,"Мир","World")
        else:_title(meta,key,"Область","Area")
    elif key=="9999" or path.startswith("3D/Bg/"):_title(meta,key,"Фон","Background")
    elif len(key)==5:
        suffix={"1":"newModel","2":"Model001–003","3":"odel01","4":"最適化前"}[key[0]]
        _title(meta,key,f"Комната {key[1:]} · {suffix}",f"Room {key[1:]} · {suffix}")
    else:_title(meta,key,"Комната","Room")
    return objects,images,meta


def _island(parent,areas,country):
    """Offer the original models separately, plus assembly by A..J slot order."""
    objects,images,meta=parent
    info=meta["_logic"][0]
    slots={r["locator"]["name_"]:r["locator"]["type_NODE_"][0]["transform"] for r in info["records"]
           if r["locator"]["name_"].startswith("locator_")}
    order=["locator_main"]+["locator_"+chr(ord("A")+i) for i in range(len(areas))]
    if set(order)!=set(slots):return
    merged=[]
    textures={}
    for slot,(parts,maps,_) in zip(order,[parent,*areas],strict=True):
        matrix=np.array(slots[slot])
        for label,view,links in parts:
            v=view["vertices"]@matrix[:3,:3].T+matrix[:3,3]
            n=view["normals"]@np.linalg.inv(matrix[:3,:3])
            n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1.e-10)
            merged.append((slot+"/"+label,dict(view,vertices=v,normals=n),links))
        textures.update(maps)
    assembled=dict(meta,slotOrder=order,sourceFiles=[path for _,_,m in (parent,*areas) for path in m["sourceFiles"]])
    _title(assembled,"999",f"Мир {country} · по порядку меток",f"World {country} · by locator order")
    return merged,textures,assembled


def _sections(source,table,code,groups):
    cache={}
    countries=[]
    for key,paths in sorted(groups.items()):
        if code.startswith("40") and len(code)==4:
            yield key,_guide(source,paths[0],key)
            continue
        value=_scene(source,table,key,paths,cache)
        if len(code)==3 and code.startswith("2"):countries.append(value)
        yield key,value
    if countries and "_logic" in countries[0][2]:
        whole=_island(countries[0],countries[1:],code[1:])
        if whole:yield "999",whole


def cells(source,table,asset):
    code,key=_target(asset.rsplit("#",1)[0])
    groups=defaultdict(list)
    for name in sorted(table):
        path=name.rsplit("#",1)[0]
        gamecode,room=_target(path)
        if gamecode!=code or not room:continue
        if _GUIDE.fullmatch(path) or (path.endswith(".PSSG") and not path.rsplit("/",1)[1].startswith("Tex")):
            groups[room].append(name)
    if not key:key=min(groups)
    check(key in groups,"PSSG map selection")
    return code,key,_sections(source,table,code,groups)


def data_rows(source,table,name):
    """Inspect scene settings and script commands without executing any of them."""
    path=name.rsplit("#",1)[0]
    check(re.fullmatch(r"3D/(Battle|Dungeon)/\d{4}/"+_EDIT,path),"PSSG settings")
    raw=source.read("object",path)
    check(len(raw)<=4<<20,"PSSG settings size")
    try:text=raw.decode("utf-8-sig")
    except UnicodeDecodeError:text=raw.decode("cp932")
    text=re.sub(r"\r+\n","\n",text)
    yield row(0,"3D script",path,text)
    pattern=r'^\s*#include\s+"([^"]+)"|^\s*(\w+)\s*\(([^()]*)\)\s*;'
    for i,match in enumerate(re.finditer(pattern,text,re.M),1):
        header,command,args=match.groups()
        line=1+text.count("\n",0,match.start(1 if header else 2))
        if header:
            target=path.rsplit("/",1)[0]+"/"+header
            link=next((p for p in table if p.rsplit("#",1)[0]==target),None)
            result=row(i,"#include",header,dict(line=line,source=target))
            if link:result["link"]=link
            yield result
        else:
            values=[a.strip() for a in args.split(",") if a.strip()]
            yield row(i,"3D",command+" · "+", ".join(values),dict(line=line,arguments=values))
