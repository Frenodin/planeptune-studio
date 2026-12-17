"""Verify two Lua panels against one stand session and its rollback."""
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
    run=Path(read(root/"live-panel.txt").strip())
    case=load(run/"outcome.json")
    require(case["case"]=="panel" and case["settings"]["SVS_LIVE_CASE"]=="panel","scenario")
    checks=load(run/"restore.json")
    require(set(checks)=={"plugins","player","idle","trial","slot"} and all(checks.values()),"restore")
    require(load(run/"rollback.json")["status"]=="rolled_back" and load(run/"apply.json")["status"]=="applied","profile")
    hashes={v["path"].split("/")[-1]:v["sha256"] for s in load(run/"plan.json")["steps"] for v in s["files"]}
    for name in ("StudioLua.dll","svs-lua.exe"):
        require(hashes[name]==sha(root/"StudioLua"/name),name)
    host=read(run/"mod/BepInEx.log")
    obs=read(run/"mod/observe.txt")
    unity=read(run/"mod/Unity.log")
    require("ready 101001" in obs and " done" in obs and obs.count("ctrl-f11 True focus True")==2 and obs.count("ctrl-f11 False focus True")==2,"keyboard")
    require("SVS dialogue route completed" in unity and "SVS dialogue failed" not in unity,"finish")
    require("combat.main" not in read(run/"mod/quest-events.tsv"),"no combat")
    require(not re.search(r"svs\.lua\|lua\.(error|invalid|limit|menu)\|",host),"runtime fault or unexpected game action")
    require("lua.menu|" not in host and obs.count(" menu False")==2,"menu conflict")
    require(obs.count("f1 True focus True")==obs.count("f1 False focus True")==6,"6 input cycles")
    require(obs.count("english False")>=2 and "english True" in obs,"language")
    config=run.parent.parent/"client/BepInEx/config/local.svsfix.cfg"
    require(sha(config)==read(root/"config-before.txt").strip().lower(),"config changed")
    calls=re.findall(r"\|lua.console\|([^\r\n]+)",host)
    require(calls==["off","on","off"],calls)
    presses=re.findall(r"\|lua.ui\|click\|([^\r\n]+)",host)
    require(presses==["local.lua.probe|route|1"]*4+["local.lua.notes|route|1"],presses)
    messages=re.findall(r"\|lua.log\|([^\r\n]+)",host)
    require(messages==["local.lua.probe|route 1 ru 1"]+["local.lua.probe|route 1 en "+str(i) for i in [2,3,4]]+["local.lua.notes|notes 1 en 0"],messages)
    require(host.count("lua.disabled|local.lua.probe")==1 and "lua.ui|removed|local.lua.probe|1" in host and "lua.action|local.lua.notes|ui.close" in host,"unload")
    saved,=(run/"mod/saves").rglob("local.lua.probe.json")
    require(load(saved)=={"stage":4},"persisted progress")
    images={name:sha(run/"mod"/(name+".png")) for name in ("ru","en","after-disable","after-close")}
    result=dict(run=run.name,checks=checks,server=calls,clicks=presses,events=messages,images=images,logs={name:sha(run/"mod"/name) for name in ("BepInEx.log","observe.txt","Unity.log")},
        packages=hashes,exceptions=re.findall(r"(?m)^\w+Exception:.*\n.*",unity))
    require(not result["exceptions"],result["exceptions"])
    (root/"results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),"utf8")
    print(run.name,"PASS",len(presses),"panel clicks")
if __name__=="__main__":verify(Path(sys.argv[1]))
