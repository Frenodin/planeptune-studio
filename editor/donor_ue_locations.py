"""UE4 streaming-level identities and editable actor placements referenced by the installed maps."""
from collections import defaultdict
from hashlib import sha256
import math
from pathlib import PurePosixPath
import re
from struct import pack,unpack_from

from donor_gbin import require
from donor_ue_core import read_package,reference,virtual
from donor_ue_data import _string
from donor_ue_world import linked_level,Level,_properties


def _graph(source):
    if hasattr(source,"_ue_world_graph"):
        return source._ue_world_graph
    parents = defaultdict(list)
    with source.pak.open("rb") as stream:
        for path,(_,pos,size,digest) in source.rows.items():
            if not path.endswith(".umap"):
                continue
            require(185<=size<=576<<20, "UE4 level size")
            stream.seek(pos)
            header = stream.read(53)
            require(header==pack("<QQQI20sBI",0,size,size,0,digest,0,0), "UE4 level entry")
            data = stream.read(min(size,4096))
            require(data[:8]==b"\xc1\x83\x2a\x9e\xfa\xff\xff\xff", "UE4 level header")
            custom, = unpack_from("<i",data,20)
            shift = 20*custom
            require(0<=custom<=16 and shift+185<=len(data), "UE4 level versions")
            stop, = unpack_from("<i",data,shift+45)
            count, = unpack_from("<i",data,shift+157)
            p = shift+161
            require(0<=count<=1024 and p+24<=stop<=len(data), "UE4 level directory")
            for _ in range(count):
                value,p = _string(data,p,stop-24)
                child = reference(source,value)
                require(child and child.endswith(".umap") and path not in parents[child], "UE4 linked level")
                parents[child].append(path)
            require(p+24==stop, "UE4 level references")
    source._ue_world_graph = parents
    return parents


def owner(source,path):
    """Only point to a parent when the source explicitly links this streaming level."""
    parents = _graph(source).get(path,[])
    if len(parents)==1:
        return parents[0]
    if re.fullmatch(r"bg/Maps/map\d{2}_\d{2}\.umap",path):
        # A map can also be reused in trials, multiplayer and cinematics.
        main = "level/bg"+PurePosixPath(path).stem[3:]+"_Lv.umap"
        if main in parents:
            return main
    return None


def context(source,pkg):
    """A raw placement export has debugging shapes and a parent with the playable geometry."""
    selected = getattr(source,"_ue_selected",None)
    if not selected or selected[1] is not pkg or not selected[0].startswith("Placement/"):
        return pkg
    linked = owner(source,selected[0])
    if not linked:
        return pkg
    root = read_package(source,linked)
    require(any(reference(source,p)==selected[0] for p in root.levels), "UE4 placement parent")
    return root


def summary_links(source,pkg,path,index):
    """Additional deterministic relationships for the data browser."""
    from donor_structured import record
    parent = owner(source,path)
    if parent:
        yield record(source.rows[parent][0],"Level",0,parent,path+"\n"+parent,parent)
    if pkg.levels or any(o.kind in ("StaticMesh","SkeletalMesh") for o in pkg.imports):
        return
    paths = {pkg.path(i):i for i in range(1,len(pkg.exports)+1)}
    for number,obj in enumerate(pkg.exports,1):
        if not (obj.kind.endswith("_C") or obj.kind=="PlayerStart") or obj.name.startswith("Default__"):
            continue
        props,_ = _properties(pkg,number)
        target = paths.get(props.get("RootComponent"))
        if target:
            linked = pkg.entry(target)
            yield record(target,linked.kind,linked.offset,obj.name,pkg.path(target),virtual(index,target,linked))


def _type(kind):
    if kind=="SpawnMonster_C":
        return "enemy"
    if kind in ("SpawnSearchingPoint_C","SpawnTreasureBox_C"):
        return "treasure"
    if kind in ("SpawnReturn_C","SpawnWarp_C","PlayerStart","WarpForcing_C","ChangeLevelFocing_C"):
        return "warp"
    if kind.startswith(("Spawn","GuardMission","Tutorial","Quest","ADV","AreaChecker","RestrictItem","SysVoice",
                        "BGMChanger","FootStepsArea","TimerEvent","EventList","Staging","CheckWait")) or kind.endswith("Mission_C"):
        return "trigger"


def _details(kind,props):
    if kind=="SpawnMonster_C":
        members = props.get("EnemyInfo",{}).get("EnemyPlacementStruct",[])
        labels = []
        for member in members:
            if "CharaId" in member:
                name = member["CharaId"].rsplit("::",1)[-1]
                labels.append(f"{name} × {member.get('出現数',1)}")
        return " · ".join(labels)
    if kind=="ADVArea_C":
        return props.get("ScriptName","")
    return ""


def _records(source,pkg,path,map_id):
    level = Level(source,pkg)
    for i,entry in enumerate(pkg.exports,1):
        kind = _type(entry.kind)
        if not kind or entry.name.startswith("Default__"):
            continue
        data,_ = _properties(pkg,i)
        if not data.get("RootComponent"):
            continue
        root = level.paths.get(data["RootComponent"])
        require(root, "UE4 locator root")
        matrix = level.transform(root)
        x,y,z = matrix[:3,3].tolist()
        yaw = math.degrees(math.atan2(-matrix[2,0],matrix[0,0]))
        token = f"13:{map_id}:{path}:{i}"
        uid = sha256(token.encode()).hexdigest()[:32]
        note = _details(entry.kind,data)
        origin = f"{entry.name} · {entry.kind} #{i}"+(" · "+note if note else "")
        # Preserve source identifiers without assigning foreign IDs or executing blueprints.
        placed = dict(id=uid,kind=kind,record=0,count=1,scale=1,yaw=yaw,x=x,y=y,z=z,origin=origin)
        record = dict(locator=dict(name_=entry.name,number_=i,**{"type_"+entry.kind+"_":[data]}),
                      entryKeys=[uid],asset=path,root=root,rootProperties=_properties(pkg,root)[0],
                      transform=matrix.tolist())
        yield record,placed


def logic(source,pkg,path):
    map_id = source.rows[path][0]
    records,entries = [],[]
    def include(current,asset):
        for row,obj in _records(source,current,asset,map_id):
            records.append(row)
            entries.append(obj)
    include(pkg,path)
    for value in pkg.levels:
        linked = reference(source,value)
        if linked:
            include(linked_level(source,pkg,linked),linked)
    require(len(entries)<=4096 and len({v["id"] for v in entries})==len(entries), "UE4 locator count")
    if entries:
        return [dict(map=map_id,path=path,dungeon=dict(levels=pkg.levels),records=records,entries=entries,mechanisms=[])]
    return []
