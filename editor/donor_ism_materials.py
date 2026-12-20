"""Resolve ISM2 effects against the indexed PAC / CPK or VII CL3 directory.

Only read members of the selected installation. Source image URIs embedded
in the geometry are labels, never filesystem paths.
"""
import re
import struct
from classic_world import png
from donor_validation import classify,issue
from rebirth_tid import Image,np


_ERRORS=(KeyError,IndexError,ValueError,OSError,struct.error)


def _members(data):
    """The entire texture table, including images called e.g. acce_c.dds.tid."""
    from rebirth_motion import region,label
    if (struct.unpack_from("<4s4I",region(data,0,20))!=(b"CL3L",0,3,2,64)
            or label(data[64:96])!="FILE_COLLECTION"):
        raise ValueError("VII CL3")
    n,size,base=struct.unpack_from("<3I",data,96)
    group=region(data,base,size)
    if not (0<n<=64 and n*560<=size):raise ValueError("CL3 directory")
    result={}
    for i in range(n):
        entry=group[560*i:560*(i+1)]
        filename=label(entry[:512]).lower()
        offset,length=struct.unpack_from("<II",entry,516)
        if offset<n*560 or offset+length>size:
            raise ValueError("CL3 bounds")
        if not filename.endswith(".tid"):continue
        if not _safe(filename) or filename in result or not length:
            raise ValueError("CL3 texture")
        result[filename]=group[offset:offset+length]
    return result


def _safe(leaf):
    return leaf and not any(ch in leaf for ch in "/\\:#\0") and leaf not in (".","..")


def inner_image(source,archive,name,index,level=0,info=None):
    """Open one indexed VII texture without decoding every sibling or mip."""
    from megadimension import tid
    file,sep,leaf=name.partition("#")
    if (source.game!=4 or not file.endswith(".cl3") or not sep or not _safe(leaf)
            or not leaf.endswith(".tid") or not 0<=level<16):
        raise ValueError("VII texture path")
    entry=source.choose(file,archive)
    if entry.index!=index or not 0<entry.size<=96<<20:raise ValueError("VII texture ID")
    images=_members(source.read(entry))
    if leaf not in images:raise ValueError("VII texture member")
    return tid(bytes(images[leaf]),level=level,info=info)


def _decode(raw,game):
    if game in (15,16,17):
        from console_tid import texture
        return texture(raw,game)
    from megadimension import tid
    from rebirth_tid import texture
    first,second=(tid,texture) if game in (4,5) else (texture,tid)
    try:return first(raw)
    except ValueError:
        # Some SHG maps use the PC Re;Birth layout and vice versa.
        return second(raw)


def _map_roots(game,folder):
    parent=folder.rstrip("/").rsplit("/",1)[0]+"/"
    root=("model/map/texture/" if game==4 else
          "model/dungeon/map/texture/" if game in (15,16) else parent+"texture/")
    return list(dict.fromkeys((folder+"texture/",folder,root,parent+"texture/")))


def _shared(game,path,view,paths,read):
    if path=="model/processor/031/heas.ism2" and game in (1,2,3,17):
        # Two exports of the White headpiece have different vertex splits
        # and two flipped quad diagonals, but all 1,060 UV points coincide.
        other="model/processor/037/head.ism2"
        if other not in paths or not any("/015_White/" in s for s in view.get("names",())):
            return None
        from donor_static import rigid
        try:
            sibling=rigid(read(other),bind_pose=True)
            if (len(view["parts"])==len(sibling["parts"])==1
                    and len(next(iter(view["parts"].values())))==len(next(iter(sibling["parts"].values())))==3056
                    and sibling.get("diffuseSamplers",{}).get("blinn20")==["head_c.dds"]):
                uv=np.unique(view["uv"],axis=0)
                if len(uv)==1060 and np.array_equal(uv,np.unique(sibling["uv"],axis=0)):
                    return other.rsplit("/",1)[0]+"/texture/"
        except _ERRORS:
            pass
        return None
    # These are re-exported parts. Check both models for the same authored
    # image URI before looking up another model's local texture directory.
    links={
        "model/weapon/071/r_weapon.ism2":("model/weapon/030/r_weapon.ism2","/002_noire/071/tex_c.dds"),
        "model/processor/193/head.ism2":("model/processor/194/head.ism2","/1001_neptune/23_"),
        "model/attach/t5139/model.ism2":("model/attach/t5209/model.ism2","/t5209/texture/001/arm_l_c.dds"),
    }
    if path not in links:return None
    other,hint=links[path]
    if other not in paths or (game==4)!=(other.startswith("model/attach/")):return None
    uri=next((x for x in view.get("names",()) if hint in x.lower() and x.lower().endswith(".dds")),None)
    if not uri:return None
    try:
        if b"\0"+uri.encode("cp932")+b"\0" in read(other):
            return other.rsplit("/",1)[0]+"/texture/"
    except _ERRORS:
        return None


def _bridge(view,paths,read):
    """PS3 bridge objects use an earlier name for the map texture set."""
    from collections import Counter
    from donor_static import rigid
    def triangles(v,key):
        uv=v["uv"][v["parts"][key]]
        return Counter(tuple(sorted(map(tuple,face))) for face in uv.tolist())
    if list(view["parts"])!=["blinn25"]:return {}
    source=triangles(view,"blinn25")
    for cell in ("002","005"):
        key=f"model/dungeon/map/0200/{cell}/model04.ism2"
        if key not in paths:continue
        try:
            other=rigid(read(key),ps3=True)
            if (other.get("diffuseSamplers",{}).get("m02_bridge")==["m02_bridge_c.dds"] and
                    not source-triangles(other,"m02_bridge")):
                return {"bridge0200_"+suffix+".tid":"m02_bridge_"+suffix+".tid"
                        for suffix in ("c","n","s")}
        except _ERRORS:
            continue
    return {}


def _uv_triangles(view,slot):
    """Canonical corner pairs, insensitive to vertex splitting and winding."""
    uv=view["uv"][view["parts"][slot]]
    # ISM2 stores two half floats, so float32 preserves both coordinates.
    corners=np.ascontiguousarray(uv,dtype="<f4").view("<u8").reshape(-1,3)
    corners.sort(axis=1)
    return corners.view("V24").ravel()


def _verified_aliases(game,path,view,paths,read):
    """Require the alternate texture's own model and matching UV triangles."""
    from donor_static import rigid
    if game==15 and re.fullmatch(r"model/dungeon/map/0200/object/mobj0[12]\.ism2",path):
        return _bridge(view,paths,read)
    try:
        if game==15 and path=="model/chara/503/motion/model.ism2":
            # The extra mesh under MOTION names Tex.dds. The adjacent export
            # splits vertices differently but covers exactly the same UV faces.
            other="model/chara/503/001.ism2"
            if (other not in paths or view.get("diffuseSamplers",{}).get("tex")!=["tex.dds"]
                    or len(view["parts"].get("tex",()))!=14820):
                return {}
            sibling=rigid(read(other),ps3=True,bind_pose=True)
            if (sibling.get("diffuseSamplers",{}).get("tex")==["tex_c.dds"] and
                    np.array_equal(np.sort(_uv_triangles(view,"tex")),
                                   np.sort(_uv_triangles(sibling,"tex")))):
                return {"tex.tid":"tex_c.tid"}
        if game==17 and path=="model/dungeon/map/2100/002/model01.ism2":
            # One map-21 export retained a map-13 normal-map label. Confirm
            # the local map-21 set via the adjacent trees. This only exposes
            # the source link and never changes the rendered base colour.
            other="model/dungeon/map/2100/001/model08.ism2"
            slot="m21_smalltreeb"
            refs=[slot+"_c.dds","m13_smalltreeb_n.dds","specular_non.dds"]
            if (other not in paths or view.get("surfaces",{}).get(slot)!=refs
                    or len(view["parts"].get(slot,()))!=57254):
                return {}
            sibling=rigid(read(other),bind_pose=True)
            refs[1]=slot+"_n.dds"
            if sibling.get("surfaces",{}).get(slot)!=refs:
                return {}
            own=np.unique(_uv_triangles(view,slot))
            shared=np.unique(_uv_triangles(sibling,slot))
            if len(own)==4416 and len(shared)==4409 and np.isin(shared,own).all():
                return {"m13_smalltreeb_n.tid":"m21_smalltreeb_n.tid"}
    except _ERRORS:
        pass
    return {}


def _panels(view,slot,leaf):
    """Two rectangular panels facing each other along Z, in source draw order."""
    if view.get("diffuseSamplers",{}).get(slot)!=[leaf]:return
    faces=view["parts"][slot]
    if faces.shape!=(4,3):return
    xyz=view["vertices"][faces].reshape(2,6,3)
    n=view["normals"][faces].reshape(2,6,3)
    if not np.allclose(n,np.array([[[0,0,1]],[[0,0,-1]]]),atol=1.e-4):return
    for plane in xyz:
        if np.ptp(plane[:,2])>1.e-4:return
        x,y=plane[:,:2].T
        if (len(np.unique(x))!=2 or len(np.unique(y))!=2 or
                len(np.unique(plane[:,:2],axis=0))!=4 or min(np.ptp(x),np.ptp(y))<1):
            return
        # A pair of triangles must cover the rectangle, sharing its diagonal.
        corners=set(map(tuple,plane[:3,:2])) & set(map(tuple,plane[3:,:2]))
        if len(corners)!=2 or not np.all(np.ptp(list(corners),axis=0)>0):return
    return xyz


def _screen_overlay(source,archive,view,link):
    """Keep the original foreground panels separate from the missing screen.dds.

    The front panels in the adjacent VII model have their own UVs. Check both
    planes, the direction of their offsets, the material and an opaque image
    from the same PAC before offering the panels to the standalone viewer.
    """
    from donor_static import rigid
    mesh="model/map/0900/003/model05.ism2"
    image="model/map/texture/m09_display_03_c.tid"
    leaf="m09_display_03_c.dds"
    try:
        rear=_panels(view,"m09_screen","screen.dds")
        if rear is None:return
        entries=[source.choose(k,archive) for k in (mesh,image)]
        if any(not 0<r.size<=4<<20 for r in entries):return
        raw,texture=(b for _,b in source.read_many(entries))
        sibling=rigid(raw,bind_pose=True)
        front=_panels(sibling,"m09_display_03",leaf)
        if front is None:return
        offset=front-rear
        depth=offset[:,:,2]*np.array([[1],[-1]])
        if (np.max(abs(offset[:,:,:2]))>.01 or np.min(depth)<=0 or
                np.max(depth)>.1 or np.max(np.ptp(offset,axis=1))>1.e-4):return
        pixels=_decode(texture,4).convert("RGBA")
        if pixels.getextrema()[3]!=(255,255):return
        target=link(image,"overlay","model05.ism2 · m09_display_03 · "+leaf)
        if target.get("archive")==archive and target.get("index")==entries[1].index:
            if "uv" in sibling:
                # Retain this draw only. The rest of model05 includes unrelated
                # trees and lines. The map collector already owns the full mesh.
                ids,local=np.unique(sibling["parts"]["m09_display_03"],return_inverse=True)
                uv=sibling["uv"][ids]
                if uv.shape==(len(ids),2) and np.isfinite(uv).all() and np.ptp(uv,axis=0).min()>0:
                    overlay=dict(vertices=sibling["vertices"][ids],normals=sibling["normals"][ids],
                                 uv=uv,parts={"model05.ism2 · m09_display_03":local.reshape(-1,3)})
                    view["_adjacentDisplay"]=(overlay,png(pixels),target)
            return target
    except _ERRORS:
        return


def _directories(game,path,folder,paths,variant,view,read):
    if "/map/" in path:return _map_roots(game,folder),None
    if folder.endswith("motion/"):folder=folder[:-7]
    if re.search(r"/texture/\d{3}/$",folder):return [folder],None
    root=folder+"texture/"
    if variant is not None:
        return [root+f"{variant:03}/"],None
    roots=[root]
    other=_shared(game,path,view,paths,read)
    if other:roots.append(other)
    if game==4:
        for directory in roots:
            bundle=next(iter(sorted(k for k in paths if k.startswith(directory) and k.endswith(".cl3"))),None)
            if bundle:return [bundle+"#"],bundle
    result=[]
    for directory in roots:
        # The lowest shipped set may be 002 or later. Do not mix palettes
        # from different numbered directories within one model.
        sets={k.rsplit("/",1)[0]+"/" for k in paths if k.startswith(directory) and k.endswith(".tid")}
        if sets:result.append(min(sets))
    return result or [root],None


def _tid(leaf):
    return leaf.lower().rsplit(".",1)[0]+".tid"


def _candidates(view,slot):
    """Prefer the diffuse samplers of the bound effect, then legacy layouts."""
    refs=view.get("diffuseSamplers",{}).get(slot)
    stem=slot.removeprefix("mat_")
    exact=[stem+"_c.tid",stem+".tid"]
    if refs:
        diffuse=list(dict.fromkeys(_tid(k) for k in refs if _safe(k)))
        # Multi-textured ground typically names the detail image first.
        return [k for k in exact if k in diffuse]+diffuse+exact
    keys=[]
    explicit=view.get("maps",{}).get(slot)
    if explicit and _safe(explicit):keys.append(explicit)
    for leaf in view.get("surfaces",{}).get(slot,()):
        if _safe(leaf) and not re.search(r"_(?:[bnsimg]|non)(?:_\d+)?\.[^.]+$",leaf):
            keys.append(_tid(leaf))
    keys.extend(exact)
    if not keys[:-2] and len(view["parts"])==1:
        keys.extend(["tex_c.tid","body_c.tid","acce_c.tid"])
    return keys


def _constant(view,slot,images):
    """An authored numeric diffuse has no missing image dependency."""
    colour=view.get("diffuseColours",{}).get(slot)
    if not colour:return None
    name="colour/"+bytes(colour).hex()
    if name not in images:
        images[name]=png(Image.new("RGBA" if len(colour)==4 else "RGB",(2,2),tuple(colour)))
    return name


def _choose(view,slot,roots,exists,aliases=None):
    leaves=_candidates(view,slot)
    for leaf in dict.fromkeys(leaves):
        if not _safe(leaf):continue
        for root in roots:
            if exists(root+leaf):return root+leaf
        if aliases and leaf in aliases:
            for root in roots:
                if exists(root+aliases[leaf]):return root+aliases[leaf]
    return roots[0]+leaves[0]


def map_materials(view,game,folder,paths,load,images,missing):
    """Bind the same effects to a complete map, sharing decoded textures."""
    roots=_map_roots(game,folder)
    bindings={}
    for slot in view["parts"]:
        key=_constant(view,slot,images) or _choose(view,slot,roots,paths.__contains__)
        bindings[slot]=key
        if key in images:continue
        if len(images)>=256:raise ValueError("GLB · material limit")
        try:
            if key not in paths:raise KeyError(key)
            images[key]=png(_decode(load(key),game))
        except _ERRORS:
            images[key]=None
            missing.append(key)
    return bindings


def _alternate(source,key):
    """Resolve unique DLC-only dependencies or the SHG base map directory."""
    rows=source.entries.get(key,())
    if len(rows)==1 and rows[0].dlc:return rows[0]
    if (source.game==5 and key.startswith("model/dungeon/map/3200/texture/") and
            len(rows)==2 and {r.archive.lower() for r in rows}=={"data/game200000.pac","data/game200002.pac"}):
        # Match the base installation order used by donor_world.collect.
        return next(r for r in rows if r.archive.lower()=="data/game200000.pac")


def _provenance(source,archive,paths,allow_alternate):
    game=source.game
    if game>5:
        arc,=(k for k,p in source.archives.items() if p.name==archive)
        table=source.table(arc)
    def link(key,role,original=None):
        record=None
        if game<=5:
            from donor_items import find
            file,sep,leaf=key.partition("#")
            entry=find(source,archive,file)
            if entry is None and allow_alternate:entry=_alternate(source,file)
            if entry and entry.size>0:
                record=dict(path=entry.name+sep+leaf,archive=entry.archive,index=entry.index)
        elif key in paths:
            actual=paths[key]
            row,index,_,_,size=table[actual]
            if size>0:record=dict(path=actual+"#"+str(row),archive=archive,index=index)
        if record:
            record.update(role=role,game=game,original=original)
            return record
        return dict(path=key,role="missing",original=original)
    return link


def _maps(link,key,refs,exists,aliases):
    # A linked CL3 member has a leaf name with no directory prefix.
    root=key[:key.rfind("#")+1] if "#" in key else key[:key.rfind("/")+1]
    result=[link(key,"colour")]
    seen={key}
    for ref in dict.fromkeys(refs):
        if not _safe(ref):continue
        candidate=root+_tid(ref)
        if not exists(candidate) and _tid(ref) in aliases:candidate=root+aliases[_tid(ref)]
        if candidate==key:result[0]["original"]=ref
        if candidate in seen:continue
        result.append(link(candidate,"reference",ref) if exists(candidate)
                      else dict(path=candidate,role="missing",original=ref))
        seen.add(candidate)
    ramp=root+"toon_shadow.tid"
    if ramp not in seen and exists(ramp):result.append(link(ramp,"ramp"))
    return result


def resolve(source,archive,name,index,view,paths,read,path,folder,variant=None,override=None):
    """Return slot bindings, PNG byte strings, diagnostics and source image links."""
    game=source.game
    view.pop("_adjacentDisplay",None)
    bindings,images,issues,links={},{},[],{}
    # Collision-only sections carry no diffuse. Use the same layer legend as
    # world_collision.visual and never put them into the visual map scene.
    if path.rsplit("/",1)[-1] in ("col_ground.ism2","col_camera.ism2"):
        ground=path.endswith("/col_ground.ism2")
        layer="collision/"+("ground" if ground else "camera")
        images[layer]=png(Image.new("RGB",(4,4),(60,201,170) if ground else (238,155,66)))
        return dict.fromkeys(view["parts"],layer),images,issues,links
    if variant is not None:
        from donor_items import find
        paths={k for k in paths if k.startswith(folder) and find(source,override,k)}
        def read(key):
            entry=find(source,override,key)
            if not entry or not 0<entry.size<=96<<20:raise ValueError("item texture")
            return source.read(entry)
    elif game<=5:
        from donor_items import find
        original_read=read
        def read(key):
            if find(source,archive,key) is None:
                entry=_alternate(source,key)
                if entry is not None:
                    if not 0<entry.size<=96<<20:raise ValueError("texture size")
                    return source.read(entry)
            return original_read(key)
    roots,bundle=_directories(game,path,folder,paths,variant,view,read)
    link=_provenance(source,override or archive,paths,variant is None)
    aliases=_verified_aliases(game,path,view,paths,read)
    local={}
    if bundle:
        try:local={bundle+"#"+k:v for k,v in _members(read(bundle)).items()}
        except _ERRORS:issues.append(issue("unknown","CL3",bundle))
    def exists(key):
        return key in local or key in paths
    def load(key):
        return bytes(local[key]) if key in local else read(key)
    flip=[]
    for slot,faces in view["parts"].items():
        key=_constant(view,slot,images)
        if key:
            bindings[slot]=key
            continue
        key=_choose(view,slot,roots,exists,aliases)
        leaf=key.rsplit("#",1)[-1].rsplit("/",1)[-1]
        face=slot.strip("_")=="face" or leaf=="face_c.tid"
        if face and game==4:flip.append(faces)
        if face and not exists(key) and folder+"face.anm" in paths:
            from donor_people import expression,face_atlas
            prefix=folder+"face/001/" if game==4 else roots[0]
            layers={}
            def layer(filename):
                title=prefix+filename.lower()
                layers[title]=link(title,"reference",filename)
                return _decode(read(title),game)
            try:
                animation=folder+"face.anm"
                image=expression(read(animation),layer)
                images[animation]=png(face_atlas(image,game))
                bindings[slot]=animation
                links[slot]=list(layers.values())
                continue
            except _ERRORS:
                issues.append(issue("unknown",slot,folder+"face.anm"))
        bindings[slot]=key
        if not exists(key):
            issues.append(issue("missing",slot,key))
            if (game==4 and path=="model/map/0900/003/model03.ism2" and
                    slot=="m09_screen" and variant is None and override is None):
                front=_screen_overlay(source,archive,view,link)
                if front:links[slot]=[front]
            continue
        refs=view.get("surfaces",{}).get(slot,())
        links[slot]=_maps(link,key,refs,exists,aliases)
        if key in images:continue
        raw=None
        try:
            raw=load(key)
            images[key]=png(_decode(raw,game))
        except _ERRORS as exc:
            issues.append(issue(classify(raw,game,exc) if raw is not None else "read",slot,key))
    if flip:
        ids=np.unique(np.concatenate(flip))
        view["uv"][ids,1]=1-view["uv"][ids,1]
    return bindings,images,issues,links
