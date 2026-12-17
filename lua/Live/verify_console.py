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
    run=Path(read(root/"live-console.txt").strip())
    case=load(run/"outcome.json")
    require(case["case"]=="console" and case["settings"]["SVS_LIVE_CASE"]=="console","scenario")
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
    require("|lua.log|local.lua.probe|entered 101001" in host,"real field")
    calls=re.findall(r"\|lua.console\|([^\r\n]+)",host)
    require(calls==["off","on"]+["inspect|local.lua.probe"]*4+["off"],calls)
    expected=["local default","local command","default deny","live map, hero and state","unknown denied","writes denied","writes denied","unchanged","disabled","local restored"]
    require(re.findall(r"^PASS (.*)$",ui,re.M)==expected,"WPF checks")
    require(ui.count("[local.lua.probe] 101001 5 366 101008")==2,"observed state")
    saved,=(run/"mod/saves").rglob("local.lua.probe.json")
    require(load(saved)=={"visit":101008},"persisted state")
    result=dict(run=run.name,checks=checks,server=calls,wpf=expected,logs={"console.log":sha(run/"console.log"),
        **{name:sha(run/"mod"/name) for name in ("BepInEx.log","observe.txt","Unity.log")}},
        packages=hashes,exceptions=re.findall(r"(?m)^\w+Exception:.*\n.*",unity))
    require(not result["exceptions"],result["exceptions"])
    (root/"results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),"utf8")
    (root/"console.log").write_text(ui,"utf8")
    print(run.name,"PASS",len(expected),"WPF checks")
if __name__=="__main__":verify(Path(sys.argv[1]))
