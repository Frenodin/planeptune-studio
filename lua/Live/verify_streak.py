"""Check state migration and the three game launches of the streak example."""
import json,re,subprocess,sys
from pathlib import Path
from verify_panel import read,load,sha,require

def offline(root):
    source=read(Path(__file__).parents[1]/"SDK/streak.lua")
    cases=[{},{"count":3},{"version":1,"count":3,"other":"keep"},{"version":2,"streak":2,"best":4},
           {"version":3},{"version":1},{"version":1,"count":-1},{"count":1.5},{"count":6},{"count":"2"},
           {"count":True},{"version":2,"streak":3,"best":1},{"version":1,"count":3,"best":5}]
    def request(state,key):
        return json.dumps(dict(protocol=1,source=source,mode="run",event="ui.click" if key else "field.enter",
                               data=dict(map=101001,key=key),world={},state=state))+"\n"
    buf="".join(request(s,None) for s in cases)+request(cases[3],"other")+request(cases[3],"best")
    out=subprocess.check_output([root/"svs-lua.exe"],input=buf.encode(),timeout=10)
    r=list(map(json.loads,out.splitlines()))
    require(len(r)==len(cases)+2,"worker response count")
    for row,n in zip(r[:3],(0,3,3)):
        require(row["state"]==dict(version=2,streak=n,best=n,**({"other":"keep"} if row is r[2] else {})),row)
    require(r[3]["state"]==cases[3] and len(r[3]["commands"])==2 and len(r[3]["logs"])==1,"idempotence")
    for row in r[4:-2]:
        require(not row["ok"] and not row.get("commands") and "state" not in row,row)
    require(r[-2]["state"]==cases[3] and not r[-2]["commands"],"wrong key")
    require(r[-1]["state"]==cases[3] and [a["op"] for a in r[-1]["commands"]]==["mod.disable"],"disable")
    return len(r)

def main(root):
    results={"offline":offline(root),"runs":{}}
    previous=None
    for case,steps,logs,state in [
            ("legacy",2,["legacy 1","legacy 2"],dict(version=1,count=2)),
            ("upgrade",3,["migrate 1 2 2","enter 103001 2 2","enter 101001 2 2","step 3 3","step 4 4","step 5 5"],dict(version=2,streak=5,best=5)),
            ("resume",1,["enter 103001 5 5","enter 101001 5 5","step 1 5"],dict(version=2,streak=1,best=5))]:
        run=Path(read(root/("live-"+case+".txt")).strip())
        require(load(run/"outcome.json")["settings"]["SVS_LIVE_STREAK"]==case,"scenario")
        if previous:require(sha(run/"seed-state.json")==previous,"mismatched save")
        checks=load(run/"restore.json")
        require(set(checks)=={"plugins","player","idle","trial","slot"} and all(checks.values()),"restore")
        require(load(run/"rollback.json")["status"]=="rolled_back" and load(run/"apply.json")["status"]=="applied","profile")
        hashes={v["path"].split("/")[-1]:v["sha256"] for s in load(run/"plan.json")["steps"] for v in s["files"]}
        for name in ("StudioLua.dll","svs-lua.exe"):require(hashes[name]==sha(root/"StudioLua"/name),name)
        source=Path(__file__).parent/("streak_v1.lua" if case=="legacy" else "../SDK/streak.lua")
        require(hashes["main.lua"]==sha(run/"local.lua.probe/main.lua") and read(source)==read(run/"local.lua.probe/main.lua"),"package")
        leg=run/"mod"
        host=read(leg/"BepInEx.log")
        obs=read(leg/"observe.txt")
        unity=read(leg/"Unity.log")
        require("ready 101001" in obs and " done" in obs and "SVS dialogue route completed" in unity,"finish")
        require("combat.main" not in read(leg/"quest-events.tsv"),"unexpected combat")
        require(not re.search(r"svs\.lua\|lua\.(error|invalid|limit|reject)\|",host) and not re.search(r"(?m)^\w+Exception:",unity),"runtime")
        v2=case!="legacy"
        for key,total in (("f1",steps+int(v2)),("f2",int(v2))):
            require(all(obs.count(f"{key} {edge} focus True")==total for edge in (True,False)),obs)
        require(re.findall(r"\|lua.log\|local.lua.probe\|([^\r\n]+)",host)==logs,case+" logs")
        presses=re.findall(r"\|lua.ui\|click\|local.lua.probe\|([^\r\n]+)",host)
        require(presses==["streak|1"]*steps+["best|2"]*int(v2),presses)
        if v2:
            require(host.count("lua.disabled|local.lua.probe")==1 and "lua.ui|removed|local.lua.probe|0" in host,"disable")
        saved,=(leg/"saves").rglob("local.lua.probe.json")
        require(load(saved)==state,"saved state")
        previous=sha(saved)
        results["runs"][case]=dict(run=run.name,logs=logs,state=state,sha256=previous,restore=checks,clicks=presses,
            evidence={n:sha(leg/n) for n in ("before.png","after.png","observe.txt","Unity.log","BepInEx.log")})
    (root/"results.json").write_text(json.dumps(results,indent=2),"utf8")
    print("PASS",results["offline"],list(results["runs"]))

if __name__=="__main__":main(Path(sys.argv[1]))
