"""Verify the WPF transcript against one stand session and its rollback."""
from pathlib import Path
import json,re,hashlib,sys

def require(test,reason):
    if not test:raise ValueError(reason)
def read(path):
    return path.read_text("utf-8-sig",errors="replace")
def load(path):
    return json.loads(path.read_bytes())
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def verify(root):
    run=Path(read(root/"live-reload.txt").strip())
    case=load(run/"outcome.json")
    require(case["case"]=="reload" and case["settings"]["SVS_LIVE_CASE"]=="console","scenario")
    checks=load(run/"restore.json")
    require(set(checks)=={"plugins","player","idle","trial","slot"} and all(checks.values()),"restore")
    require(load(run/"rollback.json")["status"]=="rolled_back" and load(run/"apply.json")["status"]=="applied","profile")
    hashes={v["path"].split("/")[-1]:v["sha256"] for s in load(run/"plan.json")["steps"] for v in s["files"]}
    for name in ("StudioLua.dll","svs-lua.exe"):
        require(hashes[name]==sha(root/"StudioLua"/name),name)
    ui=read(run/"console.log")
    host=read(run/"mod/BepInEx.log")
    obs=read(run/"mod/observe.txt")
    unity=read(run/"mod/Unity.log")
    require("ready 101001" in obs and " done" in obs and obs.count("ctrl-f11 True focus True")==3 and obs.count("ctrl-f11 False focus True")==3,"keyboard")
    require("SVS dialogue route completed" in unity and "SVS dialogue failed" not in unity,"finish")
    require("combat.main" not in read(run/"mod/quest-events.tsv"),"no combat")
    require(not re.search(r"svs\.lua\|lua\.(error|invalid|limit|action)\|",host),"runtime fault or unexpected game action")
    calls=re.findall(r"\|lua.reload\|local.lua.probe\|([^\r\n]+)",host)
    require(calls==["updated|timer","unchanged|timer","unchanged|timer","updated|timer"],calls)
    require(re.findall(r"\|lua.console\|([^\r\n]+)",host)==["off","on","edit","off"],"permission")
    sections=host.split("|lua.reload|local.lua.probe|")
    all_ticks=[]
    for i,part in enumerate(sections):
        ticks=re.findall(r"\|lua.log\|local.lua.probe\|(tick|updated) 101001 (\d+) (\d+)",part)
        clocks=re.findall(r"\|lua.log\|local.lua.clock\|other 101001 ([0-9.]+)",part)
        if i!=3:require(len(ticks)>=1,"missing live samples "+str(i))
        if i==2:require(len(ticks)>=4,"missing post-error samples")
        diff=2 if i in (1,2,3) else 1
        require(all(int(y)-int(x)==diff and tag==("updated" if diff==2 else "tick") for tag,x,y in ticks),"handler "+str(i))
        all_ticks.extend(ticks)
    clocks=re.findall(r"\|lua.log\|local.lua.clock\|other 101001 ([0-9.]+)",host)
    require(len(all_ticks)==len(clocks) and len(clocks)>=10,"one handler per timer")
    require(all(all_ticks[i][2]==all_ticks[i+1][1] for i in range(len(all_ticks)-1)),"serial state")
    saved,=(run/"mod/saves").rglob("local.lua.probe.json")
    require(load(saved)=={"calls":int(all_ticks[-1][2])},"persisted count")
    expected=["local default","local command","default deny","read-only cannot reload","live update","idempotent","syntax rejected","duplicate rejected","still current","restore code","disabled","local restored"]
    require(re.findall(r"^PASS (.*)$",ui,re.M)==expected,"WPF checks")
    result=dict(run=run.name,checks=checks,server=calls,wpf=expected,ticks=all_ticks,clock=clocks,logs={"console.log":sha(run/"console.log"),
        **{name:sha(run/"mod"/name) for name in ("BepInEx.log","observe.txt","Unity.log")}},
        packages=hashes,exceptions=re.findall(r"(?m)^\w+Exception:.*\n.*",unity))
    require(not result["exceptions"],result["exceptions"])
    (root/"results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),"utf8")
    (root/"console.log").write_text(ui,"utf8")
    print(run.name,"PASS",len(expected),"WPF checks")
if __name__=="__main__":verify(Path(sys.argv[1]))
