"""Sample independently observed animation, rendered camera, position and controller input."""
from pathlib import Path
import math,sys,re,json
from verify_panel import read,load,sha,require

def check(root):
    run=Path(read(root/"live-lookout.txt").strip())
    case=load(run/"outcome.json")
    require(case["settings"]["SVS_LIVE_CASE"]=="lookout","scenario")
    checks=load(run/"restore.json")
    require(set(checks)=={"plugins","player","idle","trial","slot"} and all(checks.values()),"restore")
    require(load(run/"rollback.json")["status"]=="rolled_back" and load(run/"apply.json")["status"]=="applied","profile")
    hashes={v["path"].split("/")[-1]:v["sha256"] for s in load(run/"plan.json")["steps"] for v in s["files"]}
    for name in ("StudioLua.dll","svs-lua.exe"):require(hashes[name]==sha(root/"StudioLua"/name),name)
    script=run/"local.lua.probe/main.lua"
    require(hashes["main.lua"]==sha(script) and read(script)==read(Path(__file__).parents[1]/"SDK/lookout.lua"),"package")
    leg=run/"mod"
    host=read(leg/"BepInEx.log")
    obs=read(leg/"observe.txt")
    unity=read(leg/"Unity.log")
    require("world ready" in obs and " done" in obs and "SVS dialogue route completed" in unity and "SVS dialogue failed" not in unity,"finish")
    require("combat.main" not in read(leg/"quest-events.tsv"),"no combat")
    require(not re.search(r"(?m)^\w+Exception:",unity) and not re.search(r"\|lua\.(error|limit|invalid)\|",host),"runtime")
    events=re.findall(r"\|lua.log\|local.lua.probe\|vista ([^\r\n]+)",host)
    require(events==["complete","cancel"],events)
    require(re.findall(r"\|lua.scene\|end\|local.lua.probe\|vista\|([^\r\n]+)",host)==["complete|6","cancel|3"],"timeline")
    views=[l.split() for l in obs.splitlines() if " view " in l]
    frames=[l.split() for l in obs.splitlines() if " frame " in l]
    def between(rows,a,b):
        values=[x for x in rows if a<float(x[2])<b]
        require(len(values)>=2,(a,b))
        return values
    def pose(row):return [float(x) for x in row[4:7]]
    def angle(q1,q2):
        a,b=([float(x) for x in row[5:9]] for row in (q1,q2))
        dot=sum(x*y for x,y in zip(a,b))/(math.hypot(*a)*math.hypot(*b))
        return math.degrees(2*math.acos(min(1.,abs(dot))))
    results={}
    for name,start,end,next_input,stop in [("complete",2.,4.45,5.05,5.9),("cancel",6.1,7.3,7.95,8.9)]:
        locked=between(views,start+.25,end-.18)
        require(all(x[11]=="True" for x in locked) and sum(float(x[12])>.7 for x in locked)>=2,"movement paused")
        drift=max(math.dist(pose(locked[0]),pose(x)) for x in locked)
        require(drift<.01,drift)
        free=between(views,next_input-.18,stop)
        moved=math.dist(pose(free[0]),pose(free[-1]))
        require(all(x[11]=="False" for x in free) and any(float(x[12])>.7 for x in free) and moved>.4,"movement restored")
        shots=between(frames,start+.45,end-.18)
        aim=min(float(x[3]) for x in shots)
        require(aim<1,"camera first target")
        anim=[float(x[10]) for x in shots if int(x[9])==1059550371]
        require(len(anim)>1 and max(anim)-min(anim)>.02,"animated")
        before=between(frames,start-.24,start)[-1]
        restored=between(frames,end+.14,next_input-.04)
        deviation=max(angle(before,x) for x in restored)
        def xyz(row):return [float(x) for x in row[13:16]]
        offset=max(math.dist(xyz(before),xyz(x)) for x in restored)
        require(offset<.05,("camera position",offset))
        require(deviation<2,("restore",deviation))
        results[name]=dict(movement_m=moved,drift_m=drift,animation=max(anim)-min(anim),aim_deg=aim,restore_deg=deviation,restore_m=offset)
    other=between(frames,3.98,4.32)
    require("vista|4|scene.shot" in host and math.dist(xyz(other[-1]),xyz(shots[0]))>1.5,"shot change")
    require(all(int(x[9])==1059550371 for x in other),"shot animation")
    results["second_deg"]=min(float(x[4]) for x in other)
    require(results["second_deg"]<1,"camera second target")
    results.update(run=run.name,checks=checks,events=events,frames=len(frames),samples=len(views),
        evidence={n:sha(leg/n) for n in ("BepInEx.log","observe.txt","Unity.log","vista.png")})
    (root/"results.json").write_text(json.dumps(results,indent=2),"utf8")
    print("PASS",results["complete"],results["cancel"])
if __name__=="__main__":check(Path(sys.argv[1]))
