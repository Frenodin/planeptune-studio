"""Run a single native battle outcome with independent Lua and game observations."""
from pathlib import Path
import sys
import json
import msvcrt
from datetime import datetime,timezone
from uuid import uuid4

sys.path[:0]=[str(Path(__file__).parents[1]),str(Path(__file__).parents[2]/"editor")]
from battle import run_client, files, cli, atomic, sha, json_bytes
from stand import CLIENT, FIXTURE, WORK, prepare, MARKER
from skill_battle import install_trial, restore_trial, OBSERVER, JOURNAL
import lua_package as kit

bin_dir, lab=map(Path,sys.argv[1:3])
case=sys.argv[3]
streak=case in ("legacy","upgrade","resume")
patrol=case in ("patrolnpc","patrolenemy")
watch=case in ("watchbegin","watchpay","watchback")
assert __debug__ and (watch or streak or patrol or case in ("exe","loss","escape","next","console","debug","reload","variables","panel","lookout"))
suite=Path(__file__).parent
live=True
schema=json.loads((suite.parent/"SDK/API.json").read_bytes())
map_id=107001 if case=="patrolnpc" else 101001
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
        source=(suite/"outcome.lua").read_text("utf8")
        for ev in schema["events"]:
            fn=ev.replace(".","_")
            source+='\nsvs.on("'+ev+'",function(e) print("EV", "'+ev+'",e.id or "-",e.map or "-",e.handle or "-",e.form or "-",e.skill or "-",e.target or "-",e.name or "-",string.sub(e.text or "-",1,150),e.next or "-",e.source or "-",e.hp or "-",e.hero or "-",e.delta or "-"); if '+fn+' then '+fn+'(e) end end)\n'
        (lab/("live-"+case+".txt")).write_text(str(run),encoding="utf-8")
    if case=="console":
        source='svs.on("field.enter",function(e) svs.state.set("visit",e.map+7) print("entered",e.map) end)\n'
    if case in ("debug","reload","variables"):
        source=(suite/"debug.lua").read_text("utf8")
    if case=="panel":source=(suite.parent/"SDK/panel.lua").read_text("utf8")
    if watch:source=(suite.parent/"SDK/watchpost.lua").read_text("utf8")
    if case=="lookout":source=(suite.parent/"SDK/lookout.lua").read_text("utf8")
    if patrol:source=(suite/"patrol.lua").read_text("utf8").replace("MAP_ID",str(map_id)).replace("KIND",case[6:])
    if streak:source=((suite/"streak_v1.lua") if case=="legacy" else (suite.parent/"SDK/streak.lua")).read_text("utf8")
    demo=run/"local.lua.probe"
    demo.mkdir()
    (demo/"main.lua").write_text(source,encoding="utf-8")
    subscriptions=["timer"] if case in ("debug","reload","variables") else schema["events"]
    if case=="panel" or streak:subscriptions=["field.enter","ui.click"]
    if patrol:subscriptions=["field.enter","ui.click","timer"]
    if watch:subscriptions=["field.enter","ui.click","inventory.changed"]
    if case=="lookout":subscriptions=["field.enter","ui.click","scene.end"]
    meta=dict(format=1,id=demo.name,events=subscriptions,enabled=True,order=0)
    if case in ("upgrade","resume"):meta["version"]="2.0.0"
    (demo/"script.json").write_bytes(kit.encode(meta))
    pkg=kit.export(bin_dir,demo,run/"Packages")
    assert kit.read_package(bin_dir,pkg)["source"].replace("\r\n","\n")==source
    bridge=kit.runtime(bin_dir,lab,run/"Packages")
    extra=[]
    if case=="panel":
        other=run/"local.lua.notes"
        other.mkdir()
        (other/"main.lua").write_bytes((suite/"panel_other.lua").read_bytes())
        (other/"script.json").write_bytes(kit.encode(dict(format=1,id=other.name,events=subscriptions,enabled=True,order=1)))
        extra.append(kit.export(bin_dir,other,run/"Packages"))
    if case in ("debug","reload","variables"):
        clock=run/"local.lua.clock"
        clock.mkdir()
        (clock/"main.lua").write_text('svs.on("timer",function(e) print("other",e.map,e.seconds) end)\n',"utf8")
        if case=="variables":
            (clock/"main.lua").write_text('svs.on("timer",function(e)\n    local clockLocal = 314159\n    svs.state.set("clockOnly",77001)\n    print("other",e.map,e.seconds)\nend)\n',"utf8")
        (clock/"script.json").write_bytes(kit.encode(dict(format=1,id=clock.name,events=["timer"],enabled=True,order=1)))
        extra.append(kit.export(bin_dir,clock,run/"Packages"))
    if case=="next":
        from editor import package
        assets=lab.parent/"164"
        verified=json.loads((assets/"verified.json").read_bytes())["files"]
        for name,digest in verified.items():
            path=assets/name
            assert sha(path)==digest
            if path.name.startswith(("local.svs.extender-","local.svs.studio.heroes-")):continue
            extra.append(path)
        from hero_editor import VERSION as heroes_version
        extra.append(package(run/"Packages","local.svs.studio.heroes",heroes_version,
            [("local.svs.heroes",">=1.2.0 <2.0.0")],
            {"StudioHeroes/StudioHeroes.dll":(bin_dir/"Editor/StudioHeroes.dll").read_bytes()}))
    native=sorted((old/"Packages").glob("*.svsmod"))
    core,=filter(lambda p:"extender" in p.name,native)
    creature,=filter(lambda p:"creatures" in p.name,native)
    encounter,=filter(lambda p:"encounter" in p.name,native)
    settings=dict(SVS_AUDIT_CREATURE="1",SVS_AUDIT_ENEMY_SOURCE="110",SVS_AUDIT_CREATURE_ID="7310",
                  SVS_AUDIT_PLACEMENT="1",SVS_AUDIT_PLACEMENT_SOLO="1",SVS_AUDIT_PLACEMENT_MAP=str(project["map"]),
                  SVS_AUDIT_PLACEMENT_BATTLE=str(project["battle"]),SVS_AUDIT_PLACEMENT_LOCATOR=str(project["locator"]))
    if live:settings.update(SVS_LIVE_MAP=str(map_id),SVS_LIVE_CASE="battle",SVS_LIVE_OUTCOME=case)
    if case in ("console","debug","reload","variables"):settings.update(SVS_LIVE_CASE="console",SVS_LIVE_OUTCOME="")
    if case=="panel":settings.update(SVS_LIVE_CASE="panel",SVS_LIVE_OUTCOME="")
    if patrol or watch or case=="lookout":settings.update(SVS_LIVE_CASE=case,SVS_LIVE_OUTCOME="")
    if streak:settings.update(SVS_LIVE_CASE="panel",SVS_LIVE_OUTCOME="",SVS_LIVE_STREAK=case)
    def restore_progress(seed):
        if watch:
            previous={"watchpay":"watchbegin","watchback":"watchpay"}[case]
            prior=Path((lab/("live-"+previous+".txt")).read_text("utf8"))
            assert prior.resolve().parent==(WORK/"Runs").resolve() and all(json.loads((prior/"restore.json").read_bytes()).values())
            dest,=seed.glob("*/SAVELIST/SAVE001.sav")
            src,=[f for f in (prior/"mod/saves").glob("*/SAVELIST/*.sav") if f.name!=dest.name]
            side=src.with_name(src.name+".svsquests.json")
            state=json.loads(side.read_bytes())
            assert sha(src).lower()==state["sha256"].lower()
            task=state["mods"][demo.name]["outpost"]
            assert (task["stage"],task["claimed"])==((1,False) if case=="watchpay" else (2,True))
            dest.write_bytes(src.read_bytes())
            dest.with_name(dest.name+".svsquests.json").write_bytes(side.read_bytes())
            atomic(run/"seed-state.json",json_bytes(state))
            return
        previous={"upgrade":"legacy","resume":"upgrade"}[case]
        prior=Path((lab/("live-"+previous+".txt")).read_text("utf8"))
        assert prior.resolve().parent==(WORK/"Runs").resolve() and all(json.loads((prior/"restore.json").read_bytes()).values())
        manual,=seed.glob("*/SAVELIST/SAVE001.sav")
        dest=manual.parent/"PlaneptuneLua"/manual.name/(demo.name+".json")
        src=prior/"mod/saves"/dest.relative_to(seed)
        assert src.stat().st_size<=32768 and not dest.exists()
        data=src.read_bytes()
        assert json.loads(data)==({"version":1,"count":2} if case=="upgrade" else {"version":2,"streak":5,"best":5})
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(data)
        (run/"seed-state.json").write_bytes(data)
    observer=lab/"LiveObserver/SvsRouteAudit.dll"
    atomic(run/"outcome.json",json_bytes(dict(case=case,settings=settings,observer=sha(observer),baseline=before[0])))
    try:
        plan=cli(bin_dir,"plan","--stand",CLIENT,"--available",core,"--available",creature,"--available",bridge,encounter,pkg,*extra)
        atomic(run/"plan.json",json_bytes(plan))
        receipt=cli(bin_dir,"apply","--stand",CLIENT,"--profile",profile,"--plan",run/"plan.json",core,creature,bridge,encounter,pkg,*extra)
        atomic(run/"apply.json",json_bytes(receipt))
        install_trial(run,{OBSERVER:observer})
        print("applied",flush=True)
        leg=run_client(run,"mod",fixture,settings,150,prepare_seed=restore_progress if case in ("upgrade","resume","watchpay","watchback") else None)
    finally:
        restore_trial()
        for f in plugins.glob("SvsRouteAudit (# Name clash * #).dll"):
            if f.is_symlink() or f.resolve().parent!=plugins.resolve() or sha(f) not in (sha(observer),before[0]["SvsRouteAudit.dll"]):continue
            held=run/(f.name+".held")
            if not held.exists():f.rename(held)
        if not idle(profile):
            atomic(run/"rollback.json",json_bytes(cli(bin_dir,"rollback","--stand",CLIENT,"--profile",profile)))
        checks=dict(plugins=files(plugins,"*")==before[0],player=player()==before[1],idle=idle(profile),
                    trial=not JOURNAL.exists(),slot=not (CLIENT/"test-saves-benchmark").exists())
        atomic(run/"restore.json",json_bytes(checks))
        print(checks,flush=True)
        assert all(checks.values())
    observed=(leg/"observe.txt").read_text("utf-8-sig")
    print(observed[-800:])
    log=(leg/"BepInEx.log").read_text("utf-8-sig",errors="replace")
    print("\n".join(l.partition("|audit.")[-1] for l in log.splitlines() if "|audit." in l)[-600:])
    assert " done" in observed
    assert "SVS dialogue failed" not in (leg/"Unity.log").read_text("utf-8-sig",errors="replace")
