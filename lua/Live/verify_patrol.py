"""Cross-check field patrols with independent game positions and original Update counters."""
from pathlib import Path
import math,sys,re,json
from verify_panel import read,load,sha,require

def check(root,kind):
    run=Path(read(root/("live-patrol"+kind+".txt")).strip())
    case=load(run/"outcome.json")
    require(case["settings"]["SVS_LIVE_CASE"]=="patrol"+kind,"scenario")
    checks=load(run/"restore.json")
    require(set(checks)=={"plugins","player","idle","trial","slot"} and all(checks.values()),"restore")
    require(load(run/"rollback.json")["status"]=="rolled_back" and load(run/"apply.json")["status"]=="applied","profile")
    hashes={v["path"].split("/")[-1]:v["sha256"] for s in load(run/"plan.json")["steps"] for v in s["files"]}
    for name in ("StudioLua.dll","svs-lua.exe"):require(hashes[name]==sha(root/"StudioLua"/name),name)
    require(hashes["main.lua"]==sha(run/"local.lua.probe/main.lua"),"package")
    leg=run/"mod"
    host=read(leg/"BepInEx.log")
    obs=read(leg/"observe.txt")
    unity=read(leg/"Unity.log")
    require(" done" in obs and "SVS dialogue route completed" in unity and "SVS dialogue failed" not in unity,"finish")
    require("combat.main" not in read(leg/"quest-events.tsv"),"no combat")
    require(not re.search(r"(?m)^\w+Exception:",unity),"Unity")
    faults=[l for l in host.splitlines() if "|lua.error|" in l]
    require(len(faults)==1 and "intentional patrol test" in faults[0],faults)
    lines=[l.split("|lua.route|")[-1].split("|") for l in host.splitlines() if "|lua.route|" in l]
    require([l[0] for l in lines]==["begin","point","point","release","begin","release"],lines)
    require(all(l[1:4]==lines[0][1:4] and l[2]==kind for l in lines),"actor")
    require(lines[3][-2:]==["complete","2"] and lines[5][-2:]==["error","0"],"release")
    def vector(v):return tuple(map(float,v.strip("()").split(",")))
    _,first,last=map(vector,lines[0][-3:])
    samples=[l.split() for l in obs.splitlines() if " patrol " in l]
    require(len(samples)>40,"positions")
    samples=[(float(l[2]),int(l[4]),tuple(map(float,l[5:8])),int(l[9])) for l in samples]
    require(len({x[1] for x in samples})==1 and (kind!="enemy" or samples[0][1]==110),"identity")
    d1=min(math.dist(first,x[2]) for x in samples if x[0]<3.2)
    d2=min(math.dist(last,x[2]) for x in samples if 1<x[0]<4)
    require(d1<.15 and d2<.15,[d1,d2])
    before=[x for x in samples if 5.2<x[0]<6.3]
    after=[x for x in samples if x[0]>7]
    movement=math.dist(before[0][2],before[-1][2])
    require(.3<movement<.9 and after[-1][3]>after[0][3]+10,"script motion and native updates")
    if kind=="enemy":require(before[0][3]==before[-1][3],"AI paused")
    if kind=="npc":
        require("enabled layout 40101" in obs and "candidate layout 40101 point 401 npc 2300" in obs,"NPC layout")
        require(math.dist(after[0][2],after[-1][2])<.05,"idle NPC after fault")
    else:
        require(math.dist(after[0][2],after[-1][2])>.1,"native enemy movement after fault")
    return dict(run=run.name,actor=samples[0][1] if kind=="enemy" else "slot 1, layout 40101",positions=len(samples),route=lines,
        errors_m=[round(d1,4),round(d2,4)],distance_m=round(movement,4),
        ticks=[before[0][3],before[-1][3],after[-1][3]],checks=checks,
        evidence={n:sha(leg/n) for n in ("BepInEx.log","observe.txt","Unity.log")})
if __name__=="__main__":
    root=Path(sys.argv[1])
    results={kind:check(root,kind) for kind in ("enemy","npc")}
    (root/"results.json").write_text(json.dumps(results,indent=2),"utf8")
    print("PASS",[(k,v["actor"],v["ticks"],v["errors_m"]) for k,v in results.items()])
