"""Compile map drafts to compact, build-bound transformation records."""
import io
import json
import math
import os
import re
import shutil
import tempfile
from pathlib import Path
from zipfile import ZipFile

from catalog import sha
from editor import cli, json_bytes, package
from editor_text import tr
from locations import map_objects
from map_detail import index_scene, scene_source, scene_member, scene_rows
from stand import BUILD, MOD, export_folder

RUNTIME = "local.svs.studio.transforms"
VERSION = "1.11.0"
ROOT = "StudioMapTransforms/"


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(tr("Повтор ключа карты", "Duplicate map key") + f" · {key}")
        result[key] = value
    return result


def read_pose(key, change):
    if not isinstance(change, dict):
        raise ValueError(key)
    if "components" in change:
        raise ValueError(tr("Компоненты Unity доступны только для чтения.", "Raw Unity components are read-only."))
    def value(field, limit, default=None):
        n = change.get(field, default)
        if type(n) not in (int, float) or not abs(n) <= limit:
            raise ValueError(f"{key} · {field}")
        return n
    offset = [value(k, 200000) for k in "xyz"]
    pivot = [value("p"+k, 200000) for k in "xyz"]
    angles = [value("tiltX", 360, 0), value("angle", 360), value("tiltZ", 360, 0)]
    uniform = value("scale", 100)
    stretch = [value("stretch"+k, 100, 1) for k in "XYZ"]
    scale = [uniform*v for v in stretch]
    if min([uniform]+stretch+scale) < .01 or max(scale) > 100:
        raise ValueError(f"{key} · scale")
    return dict(pivot=pivot, offset=offset, angles=angles, scale=scale)


def apply(point, pose):
    # Unity uses Z, X, Y, matching the reflected Z axis in the WPF viewport.
    x,y,z = [(p-c)*s for p,c,s in zip(point, pose["pivot"], pose["scale"])]
    a,b,c = map(math.radians, pose["angles"])
    x,y = x*math.cos(c)-y*math.sin(c), x*math.sin(c)+y*math.cos(c)
    y,z = y*math.cos(a)-z*math.sin(a), y*math.sin(a)+z*math.cos(a)
    x,z = x*math.cos(b)+z*math.sin(b), z*math.cos(b)-x*math.sin(b)
    return [v+p+d for v,p,d in zip((x,y,z), pose["pivot"], pose["offset"])]


def geometry_targets(a, container, wanted, passable=(), hierarchy=None):
    # Unity PathID is stable in the source file, but is not a runtime InstanceID.
    # Record the full hierarchy, including sibling indices for repeated names.
    import struct
    member, output, digest = next((m, o, h) for m,n,o,h in a.db.execute(
        "select member,name,output,sha256 from members where c=?", (container,)) if "." not in n)
    raw = scene_member(a,container,member,output,digest).read_bytes()
    stream = io.BytesIO()
    index = index_scene(a, container, member, raw, {}, stream)
    data = stream.getbuffer()
    names, parents, targets, levels = {}, {}, {}, {}
    for i in range(index["count"]):
        obj, parent, name, _, _, _, _, group, level = struct.unpack_from("<9i", data, index["offset"]+100*i)
        names[obj] = index["names"][name]
        parents[obj] = parent
        key = f"lod/{group}" if group else f"object/{obj}"
        if key in wanted:
            if key in passable and not struct.unpack_from("<i",data,index["offset"]+100*i+36)[0]:
                raise ValueError(f"Missing MeshCollider · {key}")
            levels[obj] = level
            targets.setdefault(key, []).append(obj)
    sibling, transforms = {}, {}
    for tid,off,_,_ in scene_rows(a,container,member,"Transform"):
        obj = struct.unpack_from("<i",raw,off+4)[0]
        transforms[obj] = tid
        for i in range(struct.unpack_from("<i",raw,off+52)[0]):
            sibling[struct.unpack_from("<i",raw,off+60+i*12)[0]] = i
    result = {}
    for key, ids in targets.items():
        rows = []
        for obj in ids:
            path, cur = [], obj
            while cur:
                path.append(dict(name=names[cur], index=sibling.get(transforms[cur], -1)))
                cur = parents[cur]
            rows.append(dict(id=obj, path=path[::-1], lod=levels[obj]))
        result[key] = rows
    if not hierarchy:
        return result, []
    overrides = {}
    for key, parent in hierarchy.items():
        if key not in result or f"object/{parent}" not in result:
            raise ValueError(f"GameObject · {key} → {parent}")
        child = result[key][0]["id"]
        if not parents[child]:
            raise ValueError(f"Scene root · {key}")
        overrides[child] = parent
    # Apply ancestors first. All paths refer to the unmodified source scene.
    depths = {0: 0}
    for child in overrides:
        path, seen, cur = [], set(), child
        while cur not in depths:
            if cur in seen:
                raise ValueError(tr("Цикл в дереве объектов.", "Hierarchy cycle."))
            seen.add(cur)
            path.append(cur)
            cur = overrides.get(cur, parents[cur])
        for node in reversed(path):
            depths[node] = depths[cur] + 1
            cur = node
    return result, [dict(child=result[f"object/{child}"][0], parent=result[f"object/{overrides[child]}"][0])
                    for child in sorted(overrides, key=lambda x: (depths[x], x))]


def npc_anchor(row):
    return row and row.get("kind") == "locator" and row.get("subtype") == "npc"


def decoration(data):
    if data is None:
        return None
    if not isinstance(data,dict):
        raise ValueError("Decoration")
    mode,mass,gravity,size=(data.get(k) for k in ("mode","mass","gravity","size"))
    if (type(mode) is not int or mode not in (1,2) or type(mass) not in (int,float) or not .01<=mass<=10000
            or type(gravity) is not bool or not isinstance(size,list) or len(size)!=3
            or any(type(v) not in (int,float) or not .01<=v<=100 for v in size)):
        raise ValueError("Decoration physics")
    return dict(mode=mode,mass=mass,gravity=gravity,size=size)


def instance_plan(a, rows, paths, poses, added, removed, map_id):
    used = {(r["parent"], r.get("variant"), r["slot"]) for k,r in rows.items()
            if k not in removed and r["kind"] in ("field", "stock")}
    enemies = None
    npc_numbers = {int(r["id"]) for r in rows.values() if npc_anchor(r)}
    layouts = None
    for key in removed:
        if key not in paths and not npc_anchor(rows.get(key)) and rows.get(key,{}).get("kind") not in ("field","stock"):
            raise ValueError(f"Delete · {key}")
        poses[key] = dict(pivot=[0]*3, offset=[0]*3, angles=[0]*3, scale=[1]*3)
    for key, spec in sorted(added.items()):
        if not re.fullmatch("new/[a-f0-9]{32}", key) or not isinstance(spec, dict):
            raise ValueError(key)
        template = spec.get("template")
        base = [spec.get(k) for k in "xyz"]
        if not all(type(v) in (float,int) and abs(v)<=200000 for v in base):
            raise ValueError(f"XYZ · {key}")
        pose = poses.setdefault(key,dict(pivot=base, offset=[0]*3, angles=[0]*3, scale=[1]*3))
        if not isinstance(template,str) or template.startswith("new/"):
            raise ValueError(f"Template · {key}")
        if spec.get("physics") is not None and template not in paths:
            raise ValueError(f"Decoration · {key}")
        if template in paths:
            origin = spec.get("origin")
            if not isinstance(origin,list) or len(origin)!=3 or not all(type(v) in (float,int) and abs(v)<=200000 for v in origin):
                raise ValueError(f"Origin · {key}")
            best = min(t["lod"] for t in paths[template])
            paths[key] = [t for t in paths[template] if t["lod"]==best]
            pose.update(pivot=origin,offset=[p-o+d for p,o,d in zip(base,origin,pose["offset"])])
            continue
        row = rows.get(template)
        if npc_anchor(row):
            number = spec.get("id")
            if type(number) is not int or not 1 <= number <= 65535 or number in npc_numbers or spec.get("slot", 0) != 0:
                raise ValueError(f"NPC number · {key}")
            if layouts is None:
                layouts = {}
                valid = {n["id_"] for n in a.rows("DbNpc")[1]}
                for layout in a.rows("DbNpcLayout")[1]:
                    if layout["dungeon_id_"] == map_id and layout["npc_id_"] in valid:
                        layouts.setdefault(layout["locate_"], []).append(layout["id_"])
            source = int(row["id"])
            if source not in layouts or number in layouts:
                raise ValueError(f"NPC layout · {key}")
            npc_numbers.add(number)
            rows[key] = dict(row, key=key, id=str(number), layouts=layouts[source], **dict(zip("xyz", base)))
            continue
        if not row or row["kind"] not in ("field","stock"):
            raise ValueError(f"Template · {key}")
        slot, enemy = spec.get("slot"),spec.get("id")
        if enemies is None:
            enemies = {r["id_"] for r in a.rows("DbCharaEnemy")[1] if r["id_"]}
        if type(enemy) is not int or enemy not in enemies or type(slot) is not int or not 0<=slot<6:
            raise ValueError(f"Enemy / slot · {key}")
        place = (row["parent"],row.get("variant"),slot)
        if place in used:
            raise ValueError(tr("Слот уже занят", "Occupied slot")+f" · {key}")
        used.add(place)
        rows[key] = dict(row, key=key, id=str(enemy), slot=slot, sourceId=enemy, **dict(zip("xyz",base)))
    for key in removed:
        if key in paths or npc_anchor(rows.get(key)):
            continue
        r = rows[key]
        if not any(place[:2]==(r["parent"],r.get("variant")) for place in used):
            raise ValueError(tr("Добавьте противника в пустой состав", "Add an enemy to the empty formation")+f" · {key}")


def compile_links(a, map_id, rows, edits):
    output=[]
    endpoints={map_id:rows.values()}
    for key, spec in sorted(edits.items()):
        row=rows.get(key)
        if not row or row["kind"]!="locator" or not isinstance(spec,dict):
            raise ValueError(f"Link · {key}")
        kind=row["subtype"]
        gi,ri=map(int,key.split("/")[1:])
        group=a.asset(row["asset"],"MonoBehaviour")[1].read_typetree()["map_locator_"]["locator_type_list_"][gi]
        entity=group["locator_type_"][ri]
        options=entity.get("type_"+kind+"_",[])
        if kind not in ("door","in","warp") or len(options)!=1:
            raise ValueError(f"Link source · {key}")
        mode,dest,point,menu=(spec.get(k,0) for k in ("mode","destination","point","menu"))
        if any(type(n) is not int or not 0<=n<=2147483647 for n in (mode,dest,point,menu)):
            raise ValueError(f"Link ID · {key}")
        if kind=="door":
            if mode>2 or dest or point or menu:
                raise ValueError(f"Door · {key}")
        elif kind=="in" and mode:
            if mode>3 or dest or point or (menu<=0 if mode==3 else menu!=0):
                raise ValueError(f"Exit mode · {key}")
        else:
            if mode or menu or dest==0 or (kind=="warp" and (point or dest==int(row["id"]))) or (kind=="in" and not point):
                raise ValueError(f"Destination · {key}")
            target,number=(map_id,dest) if kind=="warp" else (dest,point)
            if target not in endpoints:
                endpoints[target]=map_objects(a,scene_source(a,target)[0],target)
            if sum(1 for r in endpoints[target] if r["kind"]=="locator" and r["subtype"]==kind and r["id"]==str(number))!=1:
                raise ValueError(f"Missing destination · #{target} / #{number}")
        output.append(dict(locator=int(row["id"]),locatorName=entity["name_"],locatorType=group["type_id_"],
                           subtype=kind,mode=mode,destination=dest,point=point,menu=menu))
    return output


def compile_routes(a, map_id, rows, edits):
    output=[]
    for key,spec in sorted(edits.items()):
        row=rows.get(key)
        if not row or row["kind"]!="locator" or row["subtype"] not in ("npc_walker","enemy") or not isinstance(spec,dict):
            raise ValueError(f"Route reference · {key}")
        gi,ri=map(int,key.split("/")[1:])
        group=a.asset(row["asset"],"MonoBehaviour")[1].read_typetree()["map_locator_"]["locator_type_list_"][gi]
        entity=group["locator_type_"][ri]
        options=entity["type_"+row["subtype"]+"_"]
        if len(options)!=1 or len(options[0]["point_route_"])>1:
            raise ValueError(f"Route source · {key}")
        direction,flags,speed,maximum,points=(spec.get(k) for k in ("direction","flags","speed","maximum","points"))
        if (type(direction) is not int or direction not in range(3) or type(flags) is not int or flags not in range(4)
                or any(type(n) not in (int,float) for n in (speed,maximum)) or not 0<=speed<=maximum<=100
                or (row["subtype"]=="npc_walker" and speed<.01)
                or not isinstance(points,list) or not (3 if flags&1 else 2)<=len(points)<=256):
            raise ValueError(f"Route options · {key}")
        for i,p in enumerate(points):
            if (not isinstance(p,list) or len(p)!=3 or any(type(n) not in (float,int) or abs(n)>200000 or not math.isfinite(n) for n in p)
                    or (i and math.dist(points[i-1],p)<.01)):
                raise ValueError(f"Waypoint · {key} / {i}")
        if flags&1 and math.dist(points[-1],points[0])<.01:
            raise ValueError(f"Route loop · {key}")
        output.append(dict(locator=int(row["id"]),locatorName=entity["name_"],locatorType=group["type_id_"],
                           subtype=row["subtype"],direction=direction,flags=flags,speed=speed,maximum=maximum,points=points))
    return output


def compile_volumes(a, rows, edits, removed, added):
    if not edits:
        return []
    output = []
    groups = None
    def valid_vector(v, low):
        return isinstance(v,list) and len(v)==3 and all(type(x) in (float,int) and low<=x<=200000 for x in v)
    for key, spec in sorted(edits.items()):
        if not isinstance(spec,dict):
            raise ValueError(f"Volume · {key}")
        target, field, option = (spec.get(x) for x in ("target","field","option"))
        if (not isinstance(target,str) or not isinstance(field,str) or type(option) is not int or option<0
                or key != f"{target}/{option}/{field}" or target in removed or target not in rows):
            raise ValueError(f"Volume reference · {key}")
        row = rows[target]
        anchor = rows[added[target]["template"]] if target in added else row
        if anchor["kind"]!="locator" or not re.fullmatch("collider_[a-z_]+",field):
            raise ValueError(f"Volume locator · {key}")
        gi,ri=map(int,anchor["key"].split("/")[1:])
        if groups is None:
            groups=a.asset(anchor["asset"],"MonoBehaviour")[1].read_typetree()["map_locator_"]["locator_type_list_"]
        entry=groups[gi]["locator_type_"][ri]
        subtype=anchor["subtype"]
        options=entry.get("type_"+subtype+"_", [])
        source=options[option].get(field) if option<len(options) else None
        bounds=spec.get("bounds")
        opened=spec.get("passable",False)
        if (not isinstance(source,dict) or source["type_"] not in (1,2) or type(opened) is not bool
                or (source.get("is_trigger_") and opened)
                or (not source.get("is_trigger_") and (subtype,field) not in {("barricade","collider_wall_"),("in","collider_blockade_")})
                or not isinstance(bounds,list) or not 1<=len(bounds)<=64):
            raise ValueError(f"Trigger · {key}")
        values=[]
        for box in bounds:
            if (not isinstance(box,dict) or not valid_vector(box.get("center"),-200000)
                    or not valid_vector(box.get("size"),0.001) or type(box.get("radius")) not in (int,float)
                    or not .001<=box["radius"]<=200000):
                raise ValueError(f"Trigger dimensions · {key}")
            values.append(dict(center=box["center"],size=box["size"],radius=box["radius"]))
        output.append(dict(locator=int(row["id"]),locatorName=entry["name_"] if target not in added else "MapLocator_NPC_"+row["id"],
                           locatorType=groups[gi]["type_id_"],subtype=subtype,option=option,field=field,shape=source["type_"],
                           solid=not source["is_trigger_"],passable=opened,bounds=values))
    return output


def compile_chests(a, map_id, rows, edits):
    if not edits:
        return []
    from item_catalog import item_tables
    stock = {r["id_"]: r["stock_max_"] for _, table in item_tables(a) for r in table}
    chests = {r["id_"]:r for r in a.rows("DbTreasure")[1] if r["dungeon_id_"] == map_id}
    output, seen = [], set()
    for key, data in sorted(edits.items()):
        row = rows.get(key, {})
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            raise ValueError(f"Treasure · {key}")
        number = data.get("id")
        target = chests.get(number) if type(number) is int else None
        if not target or row.get("subtype") != "treasure" or str(target["locate_"]) != row.get("id") or number in seen:
            raise ValueError(f"DbTreasure · {key}")
        seen.add(number)
        items = data["items"]
        if len(items) > min(3,len(target["item_id_"])) or any(
                type(data.get(k)) is not int or not 0 <= data[k] <= 2**63-1 for k in ("money","coins")):
            raise ValueError(f"Treasure limits · {key}")
        original = dict(zip(target["item_id_"], target["item_stock_"]))
        rewards, used = [], set()
        for item in items:
            if not isinstance(item, dict):
                raise ValueError(f"Reward · {key}")
            code, count = item.get("id"), item.get("count")
            if (type(code) is not int or type(count) is not int or code <= 0 or count <= 0 or code in used
                    or (count > stock.get(code,0) and original.get(code) != count)):
                raise ValueError(f"DbItem · {code} × {count}")
            used.add(code)
            rewards.append(dict(id=code,count=count))
        output.append(dict(id=number,locator=target["locate_"],items=rewards,money=data["money"],coins=data["coins"]))
    return output


def compile_regions(regions):
    if not isinstance(regions,dict) or len(regions)>32:
        raise ValueError("Regions")
    result=[]
    def xyz(p):
        return isinstance(p,list) and len(p)==3 and all(type(n) in (float,int) and abs(n)<=200000 for n in p)
    def inside(r,p):
        x,y,z=r["center"]
        return (abs(x-p[0])<len(r["layout"][0])*r["cell"]/2+2 and abs(z-p[2])<len(r["layout"])*r["cell"]/2+2
                and y-2.3<p[1]<y+r["height"]+2)
    for k,r in sorted(regions.items()):
        if not re.fullmatch("[a-f0-9]{32}",k) or not isinstance(r,dict) or r.get("id")!=k:
            raise ValueError("Area ID")
        name,cell,height,gate,center,layout=(r.get(f) for f in ("name","cell","height","gate","center","layout"))
        if (not isinstance(name,str) or not name.strip() or len(name)>64 or type(r.get("interior")) is not bool
                or type(cell) not in (int,float) or not 2<=cell<=8 or type(height) not in (int,float) or not 3<=height<=15
                or not xyz(gate) or not xyz(center) or not isinstance(layout,list) or not 3<=len(layout)<=32
                or any(not isinstance(row,str) or not re.fullmatch("[.#SE]{3,32}",row) or len(row)!=len(layout[0]) for row in layout)):
            raise ValueError("Area plan")
        text="".join(layout)
        if text.count("S")!=1 or text.count("E")!=1 or inside(r,gate):
            raise ValueError("Area portal")
        w=len(layout[0])
        stack=[text.index("S")]
        seen=set(stack)
        while stack:
            n=stack.pop()
            for m in (n-1,n+1,n-w,n+w):
                if 0<=m<len(text) and abs(n%w-m%w)<=1 and text[m]!="#" and m not in seen:
                    seen.add(m)
                    stack.append(m)
        if text.index("E") not in seen:
            raise ValueError("Exit unreachable")
        for p in result:
            if (inside(p,gate) or inside(r,p["gate"]) or all(abs(a-b)<2 for a,b in zip(gate,p["gate"])) or
                    (abs(center[0]-p["center"][0])<(w*cell+len(p["layout"][0])*p["cell"])*.5+1 and
                     abs(center[2]-p["center"][2])<(len(layout)*cell+len(p["layout"])*p["cell"])*.5+1 and
                     center[1]<=p["center"][1]+p["height"]+1 and p["center"][1]<=center[1]+height+1)):
                raise ValueError("Overlapping areas")
        result.append(dict(id=k,name=name,cell=cell,height=height,gate=gate,center=center,layout=layout,interior=r["interior"]))
    return result


def environment_settings(raw):
    if raw is None:
        return None
    if not isinstance(raw,dict):
        raise ValueError("Environment")
    result={}
    for key in ("ambient","sun","sky","fog"):
        color=raw.get(key)
        if not isinstance(color,str) or not re.fullmatch("#[0-9a-fA-F]{6}",color):
            raise ValueError(f"Environment RGB · {key}")
        result[key]=color
    for key,limit in (("intensity",8),("density",1),("yaw",360),("elevation",90)):
        value=raw.get(key)
        if type(value) not in (int,float) or not 0<=value<=limit:
            raise ValueError(f"Environment · {key}")
        result[key]=value
    return result


def compile_map(a, doc, expected_map=None):
    if not isinstance(doc, dict) or doc.get("format") != 1 or doc.get("build") != BUILD:
        raise ValueError(tr("Неверная версия проекта карты.", "Wrong map project version."))
    if "components" in doc:
        raise ValueError(tr("Компоненты Unity доступны только для чтения.", "Raw Unity components are read-only."))
    number, changes = doc.get("map"), doc.get("changes")
    if type(number) is not int or (expected_map is not None and number != expected_map):
        raise ValueError(tr("ID карты не совпадает.", "Map ID mismatch."))
    added,removed=doc.get("added",{}),doc.get("removed",{})
    links=doc.get("links",{})
    routes=doc.get("routes",{})
    passable=doc.get("passable",{})
    hierarchy=doc.get("hierarchy",{})
    regions=compile_regions(doc.get("regions",{}))
    environment=environment_settings(doc.get("environment"))
    volumes=doc.get("volumes",{})
    treasures=doc.get("treasures",{})
    if not all(isinstance(d, dict) for d in (changes,added,removed,treasures,volumes,passable,routes,links,hierarchy)) or not (changes or added or removed or treasures or volumes or passable or routes or links or environment or regions or hierarchy):
        raise ValueError(tr("Нет сохранённых изменений карты.", "No saved map changes."))
    folder, source, _, container = scene_source(a, number)
    if doc.get("source") != source:
        raise ValueError(tr("Исходная сцена изменилась.", "Source scene mismatch."))
    poses = {k:read_pose(k,v) for k,v in sorted(changes.items())}
    for key,value in passable.items():
        if not re.fullmatch("object/[0-9]+",key) or value is not True or key in removed:
            raise ValueError(f"MeshCollider · {key}")
        poses.setdefault(key,dict(pivot=[0,0,0],offset=[0,0,0],angles=[0,0,0],scale=[1,1,1]))
    keys=set(poses)|set(removed)|{s["template"] for s in added.values() if isinstance(s,dict) and isinstance(s.get("template"),str)}
    geometry = {k for k in keys if k.startswith(("object/", "lod/"))}
    for child,parent in hierarchy.items():
        if (not re.fullmatch("object/[1-9][0-9]*",child) or type(parent) is not int or parent<=0
                or child in removed or f"object/{parent}" in removed):
            raise ValueError(f"GameObject · {child}")
        geometry.update((child, f"object/{parent}"))
    paths,edges = geometry_targets(a,container,geometry,passable,hierarchy) if geometry else ({},[])
    rows = unique((r["key"],r) for r in map_objects(a,folder,number)) if keys-geometry or treasures or volumes or routes or links else {}
    instance_plan(a,rows,paths,poses,added,removed,number)
    # A group's centre is distinct from its member pins. Carry the group
    # transformation through to each member, including unedited slots.
    for key, row in rows.items():
        if row["kind"] in ("field", "stock") and key not in poses and row["parent"] in poses:
            poses[key] = dict(pivot=[row[k] for k in "xyz"], offset=[0,0,0], angles=[0,0,0], scale=[1,1,1])
    groups = None
    records = []
    for key in sorted(poses,key=lambda k:(0 if k in added else 2 if k in removed else 1,k)):
        pose=poses[key]
        op = dict(action="add",template=added[key]["template"]) if key in added else dict(action="remove") if key in removed else {}
        if key in paths:
            if key in passable:op["passable"]=True
            if key in added and added[key].get("physics") is not None:
                op["physics"]=decoration(added[key]["physics"])
            records.append(dict(kind="geometry",key=key,targets=paths[key],**pose,**op))
            continue
        row = rows.get(key)
        if not row:
            raise ValueError(tr("Объект не найден", "Object not found") + f" · {key}")
        parent = row.get("parent")
        base = [row[k] for k in "xyz"]
        chain = []
        if parent in poses:
            chain.append(dict(poses[parent], pivot=[rows[parent][axis] for axis in "xyz"]))
        if chain:
            base = apply(base, chain[0])
        # SceneEdits.Adjustment uses the current parent-transformed pivot.
        # Stored px/py/pz may predate a subsequent edit of the group.
        pose = dict(pose, pivot=base)
        entry = dict(key=key, kind=row["kind"], id=int(row["id"]), position=apply(base,pose),
                     parents=chain, **pose, **op)
        if row["kind"] in ("field", "locator", "resident"):
            anchor = rows[parent] if parent else row
            if key in added and npc_anchor(row):
                anchor = rows[added[key]["template"]]
            gi, ri = map(int, anchor["key"].split("/")[1:])
            if groups is None:
                obj = a.asset(anchor["asset"], "MonoBehaviour")[1]
                groups = obj.read_typetree()["map_locator_"]["locator_type_list_"]
            locator = groups[gi]["locator_type_"][ri]
            entry.update(locator=locator["number_"], locatorName=locator["name_"], group=gi, index=ri,
                         locatorType=groups[gi]["type_id_"])
            if row["kind"] == "field":
                enemy, slot, variant = locator["type_enemy_"][0], row["slot"], row["variant"]-1
                member = enemy["db_battle_locates_"][variant]["enemy_"][slot]
                pin=member["pin_point_"] or slot+1
                if not 1<=pin<=len(enemy["enemy_set_"][variant]["pin_list_"]):
                    raise ValueError(f"Pin · {key}")
                entry.update(variant=variant, slot=slot, pin=pin)
            else:
                entry.update(baseRotation=[locator["quaternion_"][k] for k in "xyzw"],
                             baseScale=[locator["scale_"][k] for k in "xyz"])
                if npc_anchor(row) and (key in added or key in removed):
                    entry.update(kind="npc", layouts=row.get("layouts", []))
                if row["kind"] == "resident":
                    entry["layout"] = int(key.split("/")[-1])
        elif row["kind"] in ("battle","stock"):
            entry["battle"] = int(key.split("/")[1])
            if parent:
                entry["slot"] = row["slot"]
        else:
            raise ValueError(key)
        records.append(entry)
    payload=dict(format=1, build=BUILD, map=number, source=source, folder=folder, changes=records)
    if edges:
        payload["hierarchy"]=edges
    if regions:
        payload["regions"]=regions
    if environment:
        payload["environment"]=environment
    if links:
        payload["links"]=compile_links(a,number,rows,links)
    if routes:
        payload["routes"]=compile_routes(a,number,rows,routes)
    if volumes:
        payload["volumes"]=compile_volumes(a,rows,volumes,removed,added)
    if treasures:
        payload["treasures"]=compile_chests(a,number,rows,treasures)
    return payload


def export_map(assets, project, bin_dir, expected_map=None, output=None, snapshot=None):
    if not project or not project.name.lower().endswith(".svsmap.json"):
        raise ValueError(tr("Выберите .svsmap.json", "Choose a .svsmap.json file"))
    raw = project.read_bytes()
    text = raw.decode("utf-8-sig")
    if snapshot is not None and text != snapshot:
        raise ValueError(tr("Карта изменилась. Откройте её заново.", "Map changed. Reopen it."))
    doc = json.loads(text, object_pairs_hook=unique)
    payload = compile_map(assets, doc, expected_map)
    number = payload["map"]
    root = output or export_folder(project.parent/"Экспорт", "Maps")
    root.mkdir(exist_ok=True, parents=True)
    stage = Path(tempfile.mkdtemp(dir=root, prefix=".map-"))
    try:
        runtime = package(stage, RUNTIME, VERSION, [], {
            ROOT+"StudioMapTransforms.dll": (bin_dir/"Editor/StudioMapTransforms.dll").read_bytes()})
        rel = ROOT+f"Maps/{number}.json"
        archive = package(stage, f"local.svs.studio.map.{number}", VERSION, [(RUNTIME,f">={VERSION} <2.0.0")],
                          {rel: json_bytes(payload)})
        cli(bin_dir, "verify", runtime, archive)
        with ZipFile(archive) as z:
            if json.loads(z.read("payload/BepInEx/plugins/"+rel)) != payload:
                raise ValueError(tr("Ошибка сверки карты.", "Map verification failed."))
        if raw != project.read_bytes():
            raise ValueError(tr("Карта изменилась во время экспорта.", "Map changed during export."))
        dest = root/f"{number}-{sha(archive)[:12]}-{sha(runtime)[:12]}"
        if dest.exists():
            if any(not (dest/p.name).is_file() or sha(dest/p.name)!=sha(p) for p in (runtime,archive)):
                raise FileExistsError(dest)
        else:
            os.rename(stage,dest)
        return dict(directory=str(dest), archive=str(dest/archive.name), runtime=str(dest/runtime.name),
                    count=len(payload.get("regions",[]))+(1 if payload.get("environment") else 0)+len(doc["changes"].keys() | doc.get("added",{}).keys() | doc.get("removed",{}).keys() | doc.get("treasures",{}).keys() | doc.get("volumes",{}).keys() | doc.get("hierarchy",{}).keys() | doc.get("passable",{}).keys() | doc.get("routes",{}).keys() | doc.get("links",{}).keys()),
                    size=(dest/archive.name).stat().st_size)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
