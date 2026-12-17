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
    run=Path(read(root/"live-variables.txt").strip())
    case=load(run/"outcome.json")
    require(case["case"]=="variables" and case["settings"]["SVS_LIVE_CASE"]=="console","scenario")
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
    require("ready 101001" in obs and " done" in obs and obs.count("ctrl-f11 True focus True")==2 and obs.count("ctrl-f11 False focus True")==2,"keyboard")
    require("SVS dialogue route completed" in unity and "SVS dialogue failed" not in unity,"finish")
    require("combat.main" not in read(run/"mod/quest-events.tsv"),"no combat")
    require(not re.search(r"svs\.lua\|lua\.(error|invalid|limit|action)\|",host),"runtime fault or unexpected game action")
    require("|lua.debug|attach|local.lua.probe|timer" in host,"attach")
    calls=re.findall(r"\|lua.debug\|([^\r\n]+)",host)
    expected=["attach|local.lua.probe|timer","start|local.lua.probe|timer","pause|local.lua.probe|timer|4","step|local.lua.probe","pause|local.lua.probe|timer|5","step|local.lua.probe","pause|local.lua.probe|timer|6","disconnect|local.lua.probe","detach|local.lua.probe","finished|local.lua.probe"]
    expected+=["attach|local.lua.clock|timer","start|local.lua.clock|timer","pause|local.lua.clock|timer|4","disconnect|local.lua.clock","detach|local.lua.clock","finished|local.lua.clock"]
    require(calls==expected,calls)
    paused=host.split("|"+expected[2]+"\n")[1].split("|"+expected[3]+"\n")[0]
    ticks=re.findall(r"\|lua.log\|local.lua.clock\|other 101001 ([0-9.]+)",paused)
    require(len(ticks)>=2 and float(ticks[-1])-float(ticks[0])>=.9,"parallel timer while paused")
    require("lua.log|local.lua.probe" not in paused,"no early commit")
    ticks=re.findall(r"\|lua.log\|local.lua.probe\|tick 101001 (\d+) (\d+)",host)
    require(len(ticks)>=3 and all(int(x)+1==int(y) for x,y in ticks) and all(ticks[i][1]==ticks[i+1][0] for i in range(len(ticks)-1)),"serial state")
    saved,=(run/"mod/saves").rglob("local.lua.probe.json")
    require(load(saved)=={"calls":int(ticks[-1][1])},"persisted count")
    expected=["local default","local command","default deny","different source rejected","paused on 4","visible four","locals on 4","stepped to 5","visible five","computed local on 5","visible six","cleared after detach","visible other","second mod isolated","cleared after second","disabled","local restored"]
    require(re.findall(r"^PASS (.*)$",ui,re.M)==expected,"WPF checks")
    views={label:read(run/f"mod/vars-{label}.txt") for label in ["four","five","six","other"]}
    first=views["four"]
    before=int(re.search(r"before = (\d+)",first)[1])
    require("after =" not in first,"before declaration")
    for n,key in enumerate(["four","five","six"],4):
        view=views[key]
        require(f"local.lua.probe · timer · {n}" in view and "clockOnly" not in view and "clockLocal" not in view,"isolation")
        require("map = 101001" in view and f"before = {before}" in view,"current map")
        if n>4:require(f"after = {before+1}" in view,"next local")
        require(re.findall(r"calls = (\d+)",view)==[str(before),str(before+(n==6))],"state vs prior")
    require("calls =" not in views["other"] and "clockLocal = 314159" in views["other"] and views["other"].count("clockOnly = 77001")==2,"clock variables")
    require(f"tick 101001 {before} {before+1}" in host,"actual committed value")
    result=dict(run=run.name,checks=checks,server=calls,wpf=expected,variables=views,logs={"console.log":sha(run/"console.log"),
        **{name:sha(run/"mod"/name) for name in ("BepInEx.log","observe.txt","Unity.log")}},
        packages=hashes,exceptions=re.findall(r"(?m)^\w+Exception:.*\n.*",unity))
    require(not result["exceptions"],result["exceptions"])
    (root/"results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),"utf8")
    (root/"console.log").write_text(ui,"utf8")
    print(run.name,"PASS",len(expected),"WPF checks")
if __name__=="__main__":verify(Path(sys.argv[1]))
