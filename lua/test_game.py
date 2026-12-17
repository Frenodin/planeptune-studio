"""One isolated stock-slot placement, stopping on first contact. Requires an existing prepared stand."""
from pathlib import Path
import sys
import json
import msvcrt
from datetime import datetime,timezone
from uuid import uuid4

sys.path[:0]=[str(Path(__file__).parent),str(Path(__file__).parents[1]/"editor")]
from battle import run_client, files, cli, atomic, sha, json_bytes
from stand import CLIENT, FIXTURE, WORK, prepare, MARKER
from skill_battle import install_trial, restore_trial, OBSERVER, JOURNAL
import lua_package as kit

bin_dir, lab=map(Path,sys.argv[1:3])
live=sys.argv[3:4]==["--live"]
if live:
    case=sys.argv[4]
    map_id=int(sys.argv[5])
    suite=Path(__file__).parent/"Live"
    schema=json.loads((suite.parent/"SDK/API.json").read_bytes())
old=WORK/"Runs/20261212T165720Z-b32f14"
project=json.loads((old/"project.json").read_bytes())
enemy,=project["enemies"]
assert (enemy["level"],enemy["sourceId"],enemy["stats"]["hp"],enemy["id"])==(1,110,288,7310)
fixture=json.loads((FIXTURE/"Sources/stock-slot.json").read_text("utf-8-sig"))
plugins=CLIENT/"BepInEx/plugins"
assert sha(plugins/"SvsStandSaves.dll")==next(p["sha256"] for p in fixture["plugins"] if p["file"]=="SvsStandSaves.dll")
assert (CLIENT/MARKER).exists() and not JOURNAL.exists() and not (CLIENT/"test-saves-benchmark").exists()
profile=WORK/"lua-profile"
profile.mkdir(exist_ok=True)
def idle(directory):
    ptr=directory/"transaction.json"
    if not ptr.exists():return True
    tx=json.loads(ptr.read_bytes())["transaction"]
    return (directory/"transactions"/tx/"rolled_back").is_file()
assert idle(profile) and idle(WORK/"profile")
def player():
    cloud=Path(fixture["remote_path"])
    return files(Path(fixture["real_root"]),"*.sav"),sha(cloud) if cloud.exists() else None

source="""svs.on("game.start",function(e) print("lua_start", e.build) end)
svs.on("field.enter",function(e)
    local map=svs.map.get()
    print("lua_map",map.id,map.objects,map.triggers)
    local h=svs.hero.get()
    local sk=svs.skill.get(2011)
    local quest=svs.quest.get(1230)
    local bag=svs.inventory.get(200502)
    if sk and quest and bag then print("lua_records",sk.id,quest.id,bag.id) end
    local object=svs.object.get(23000001)
    if object then print("lua_object",object.id,object.name) end
    if h then svs.hero.stat(h.id,"str",1) end
    if h then print("lua_hero",h.id,h.hp,h.level,h.form,h.str) end
    svs.state.set("map",e.map)
    svs.ui.notify("Lua · "..e.map)
end)
svs.on("battle.start",function(e)
    print("lua_battle",e.map,svs.battle.get().active,svs.map.get().triggers)
    print("lua_saved",svs.state.get("map") or 0)
    local enemy=svs.enemy.get(7310)
    if enemy then print("lua_enemy", enemy.id,enemy.hp) end
end)
svs.on("enemy.spawn",function(e)
    if e.id==7310 then print("lua_spawn",e.id,svs.enemy.get(e.handle).hp) end
end)"""
with (WORK/"battle.lock").open("a+b") as lock:
    lock.seek(0)
    msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    prepare()
    before=files(plugins,"*"),player()
    run=WORK/"Runs"/(datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+uuid4().hex[:6])
    run.mkdir()
    print(run,flush=True)
    (lab/"last-game.txt").write_text(str(run),encoding="utf-8")
    if live:
        import re
        source=(suite/(case+".lua")).read_text("utf8")
        for ev in schema["events"]:
            fn=ev.replace(".","_")
            source+='\nsvs.on("'+ev+'",function(e) print("EV", "'+ev+'",e.id or "-",e.map or "-",e.handle or "-",e.form or "-",e.skill or "-",e.target or "-",e.name or "-",string.sub(e.text or "-",1,150),e.next or "-",e.source or "-",e.hp or "-",e.hero or "-",e.delta or "-"); if '+fn+' then '+fn+'(e) end end)\n'
        (lab/("live-"+case+".txt")).write_text(str(run),encoding="utf-8")
    demo=run/"local.lua.probe"
    demo.mkdir()
    (demo/"main.lua").write_text(source,encoding="utf-8")
    (demo/"script.json").write_bytes(kit.encode(dict(format=1,id=demo.name,events=schema["events"] if live else ["game.start","field.enter","battle.start","enemy.spawn"],enabled=True,order=0)))
    pkg=kit.export(bin_dir,demo,run/"Packages")
    assert kit.read_package(bin_dir,pkg)["source"].replace("\r\n","\n")==source
    bridge=kit.runtime(bin_dir,lab/"Сборка",run/"Packages")
    extra=[]
    if live:
        receiver=run/"local.receiver"
        receiver.mkdir()
        (receiver/"main.lua").write_text('svs.on("message",function(e) print("received",e.sender,e.name,e.value) end)',encoding="utf8")
        (receiver/"script.json").write_bytes(kit.encode(dict(format=1,id=receiver.name,events=["message"],enabled=True,order=1)))
        extra=[kit.export(bin_dir,receiver,run/"Packages")]
    elif len(sys.argv)>3:
        bound=Path(sys.argv[3])
        assert kit.read_package(bin_dir,bound)["info"]["target"]["id"]==23000001
        extra=[bound]
    native=sorted((old/"Packages").glob("*.svsmod"))
    core,=filter(lambda p:"extender" in p.name,native)
    creature,=filter(lambda p:"creatures" in p.name,native)
    encounter,=filter(lambda p:"encounter" in p.name,native)
    settings=dict(SVS_AUDIT_CREATURE="1",SVS_AUDIT_ENEMY_SOURCE="110",SVS_AUDIT_CREATURE_ID="7310",
                  SVS_AUDIT_PLACEMENT="1",SVS_AUDIT_PLACEMENT_SOLO="1",SVS_AUDIT_PLACEMENT_MAP=str(project["map"]),
                  SVS_AUDIT_PLACEMENT_BATTLE=str(project["battle"]),SVS_AUDIT_PLACEMENT_LOCATOR=str(project["locator"]))
    if live:settings.update(SVS_LIVE_MAP=str(map_id),SVS_LIVE_CASE=case)
    try:
        install_trial(run,{OBSERVER:lab/"Сборка/LiveObserver/SvsRouteAudit.dll" if live else bin_dir/"Editor/SvsRouteAudit.dll"})
        plan=cli(bin_dir,"plan","--stand",CLIENT,"--available",core,"--available",creature,"--available",bridge,encounter,pkg,*extra)
        atomic(run/"plan.json",json_bytes(plan))
        receipt=cli(bin_dir,"apply","--stand",CLIENT,"--profile",profile,"--plan",run/"plan.json",core,creature,bridge,encounter,pkg,*extra)
        atomic(run/"apply.json",json_bytes(receipt))
        print("applied",flush=True)
        leg=run_client(run,"mod",fixture,settings,150)
    finally:
        try:
            if not idle(profile):
                atomic(run/"rollback.json",json_bytes(cli(bin_dir,"rollback","--stand",CLIENT,"--profile",profile)))
        finally:
            restore_trial()
        assert (files(plugins,"*"),player())==before
        print("rollback, plugins, player saves and cloud index OK",flush=True)
    log=(leg/"BepInEx.log").read_text("utf-8-sig",errors="replace")
    if live:
        print("\n".join(l.partition("svs.lua|")[-1] for l in log.splitlines() if "svs.lua|" in l and "lua.done" not in l)[-2600:])
        if (leg/"observe.txt").exists():print((leg/"observe.txt").read_text("utf-8-sig")[-500:])
        assert "lua_start" in log or "EV game.start" in log
        assert 'SVS dialogue failed' not in (leg/"Unity.log").read_text("utf-8-sig",errors="replace")
        sys.exit(0)
    print("\n".join(l for l in log.splitlines() if "lua" in l.lower())[:2400])
    assert "lua_start" in log and "lua_map" in log and "lua_battle" in log and "lua.error" not in log
    import re
    assert re.search(r'lua_map 101001 [1-9]\d* [1-9]\d*',log)
    assert 'lua_records 2011 1230 200502' in log
    saved,=(leg/"saves").rglob("local.lua.probe.json")
    assert json.loads(saved.read_bytes())["map"]==101001
    if extra:assert "lua.action|local.map101001.object23000001.field.enter|ui.notify" in log
    print("lua.save verified, map script",bool(extra))
