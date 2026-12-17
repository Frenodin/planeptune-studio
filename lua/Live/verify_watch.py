"""Compare native manual saves, Lua objectives and inventory across three independent processes."""
from pathlib import Path
import json,re,sys
from verify_panel import read,load,sha,require

def check(root):
    results={}
    previous=None
    for case,stock,actions,stage in [
        ("watchbegin",[0,0],["watch true 0 false","advanced 1"],1),
        ("watchpay",[0,1],["watch false 1 false","advanced 2","claim true","claim false"],2),
        ("watchback",[1,1],["watch false 2 true","claim false"],None)]:
        run=Path(read(root/("live-"+case+".txt")).strip())
        require(load(run/"outcome.json")["settings"]["SVS_LIVE_CASE"]==case,"scenario")
        checks=load(run/"restore.json")
        require(set(checks)=={"plugins","player","idle","trial","slot"} and all(checks.values()),"restore")
        require(load(run/"rollback.json")["status"]=="rolled_back" and load(run/"apply.json")["status"]=="applied","profile")
        hashes={v["path"].split("/")[-1]:v["sha256"] for s in load(run/"plan.json")["steps"] for v in s["files"]}
        for name in ("StudioLua.dll","svs-lua.exe"):require(hashes[name]==sha(root/"StudioLua"/name),name)
        script=run/"local.lua.probe/main.lua"
        require(hashes["main.lua"]==sha(script) and read(script)==read(Path(__file__).parents[1]/"SDK/watchpost.lua"),"package")
        leg=run/"mod"
        host=read(leg/"BepInEx.log")
        obs=read(leg/"observe.txt")
        unity=read(leg/"Unity.log")
        require("ready 101001" in obs and " done" in obs and "SVS dialogue route completed" in unity and "SVS dialogue failed" not in unity,"finish")
        require("combat.main" not in read(leg/"quest-events.tsv"),"no combat")
        if case=="watchback":require("leave field" in obs and "world ready" in obs,"world exit")
        require(not re.search(r"(?m)^\w+Exception:",unity) and not re.search(r"\|lua\.(error|limit|invalid)\|",host),"runtime")
        bag=[int(n) for n in re.findall(r"stock (?:before|after) (\d+)",obs)]
        require(bag==stock,bag)
        log=[s for s in re.findall(r"\|lua.log\|local.lua.probe\|([^\r\n]+)",host) if not s.startswith("outside ")]
        require(log==actions,log)
        require(host.count("lua.reward|local.lua.probe|outpost|200502|1")==int(case=="watchpay"),"reward")
        require(obs.count("f1 True focus True")==obs.count("f1 False focus True")==len(actions)-1,"keys")
        manual,=(leg/"saves").glob("*/SAVELIST/SAVE001.sav")
        slot=manual.parent
        def state(file,level):
            side=file.with_name(file.name+".svsquests.json")
            data=load(side)
            require(data["sha256"].lower()==sha(file) and data["format"]==1,"slot mismatch")
            require(list(data["mods"])==["local.lua.probe"],"mod identity")
            tasks=data["mods"]["local.lua.probe"]
            require(list(tasks)==["outpost"],"one quest")
            q=tasks["outpost"]
            require((q["stage"],q["total"],q["claimed"],q["item"],q["count"])==(level,2,level==2,200502,1),q)
            return dict(save=sha(file),side=sha(side),quest=q)
        if previous:
            require(previous==state(manual,previous["quest"]["stage"]),"progress continuity")
            require("lua.quests|loaded|SAVE001.sav|1" in host,"load")
        auto=state(slot.parent/"SAVELISTAUTO/SAVE000.sav",previous["quest"]["stage"] if previous else 0)
        if stage:
            require(" saved" in obs and "lua.quests|saved|SAVE002.sav|1" in host,"new save")
            previous=state(slot/"SAVE002.sav",stage)
        results[case]=dict(run=run.name,stock=bag,log=log,auto=auto,manual=previous,restore=checks,
            evidence={n:sha(leg/n) for n in ("BepInEx.log","observe.txt","Unity.log","before.png","after.png")})
    (root/"results.json").write_text(json.dumps(results,indent=2,ensure_ascii=False),"utf8")
    print("PASS",[(k,v["stock"],v["manual"]["quest"]["stage"]) for k,v in results.items()])
if __name__=="__main__":check(Path(sys.argv[1]))
