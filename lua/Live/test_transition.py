"""Paired map transition on the prepared shared stand, no combat, no player save writes."""
from datetime import datetime, timezone
import json
import msvcrt
from pathlib import Path
import sys
from uuid import uuid4

manager = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(manager/"editor"), str(manager/"lua")]
from battle import run_client, files, cli, atomic, sha, json_bytes
from stand import CLIENT, FIXTURE, WORK, prepare, MARKER, DEFAULT_WORK
from skill_battle import install_trial, restore_trial, OBSERVER, JOURNAL
import lua_package as kit

lab = manager.parents[1]/"Разработка 150"
bin_dir = manager/"gui/bin"
plugins = CLIENT/"BepInEx/plugins"
profile = WORK/"lua-profile"
fixture = json.loads((FIXTURE/"Sources/stock-slot.json").read_text("utf-8-sig"))
def snapshot():
    cloud = Path(fixture["remote_path"])
    return files(plugins,"*"), files(Path(fixture["real_root"]),"*.sav"), sha(cloud) if cloud.exists() else None

def idle(directory):
    ptr = directory/"transaction.json"
    if not ptr.exists(): return True
    tx = json.loads(ptr.read_bytes())["transaction"]
    return (directory/"transactions"/tx/"rolled_back").is_file()

def trial(mode, delay, variant):
    if variant not in ("trace","plain","release","fixed"): raise ValueError(variant)
    if mode not in ("control","lua") or delay < 0: raise ValueError(mode)
    if CLIENT != DEFAULT_WORK/"client" or not (CLIENT/MARKER).exists(): raise ValueError("No shared stand")
    prepare()
    assert not JOURNAL.exists() and not (CLIENT/"test-saves-benchmark").exists()
    assert idle(profile) and idle(WORK/"profile")
    before = snapshot()
    assert set(before[0]) == {"SvsFix.dll","SvsRouteAudit.dll","SvsStandSaves.dll"}
    assert before[0]["SvsStandSaves.dll"] == next(p["sha256"] for p in fixture["plugins"] if p["file"]=="SvsStandSaves.dll")
    run = WORK/"Runs"/(datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+uuid4().hex[:6])
    run.mkdir()
    print(mode,delay,run.name,flush=True)
    settings = dict(SVS_AUDIT_CREATURE="1",SVS_AUDIT_ENEMY_SOURCE="110",SVS_AUDIT_CREATURE_ID="7310",
                    SVS_AUDIT_PLACEMENT="1",SVS_AUDIT_PLACEMENT_SOLO="1",SVS_AUDIT_PLACEMENT_MAP="101001",
                    SVS_AUDIT_PLACEMENT_BATTLE="11",SVS_AUDIT_PLACEMENT_LOCATOR="1",
                    SVS_LIVE_MAP="101001",SVS_LIVE_CASE="transition",SVS_LIVE_DELAY=str(delay),
                    SVS_LIVE_TRACE=str(int(variant=="trace")),SVS_LIVE_RELEASE=str(int(variant in ("release","fixed"))),
                    SVS_LIVE_WAIT=str(int(variant=="fixed")))
    observer = lab/"249/LiveObserver/SvsRouteAudit.dll"
    record = dict(run=run.name,mode=mode,settings=settings,observer=sha(observer),plugins=before[0],restored=False)
    atomic(run/"transition.json",json_bytes(record))
    try:
        install_trial(run,{OBSERVER:observer})
        if mode=="lua":
            demo = run/"local.lua.transition"
            demo.mkdir()
            (demo/"main.lua").write_text('svs.on("field.enter",function(e) print("transition_enter", e.map) end)',encoding="utf-8")
            (demo/"script.json").write_bytes(kit.encode(dict(format=1,id=demo.name,events=["field.enter"],enabled=True,order=0)))
            pkg = kit.export(bin_dir,demo,run/"Packages")
            core = WORK/"Runs/20261212T165720Z-b32f14/Packages/local.svs.extender-1.0.0.svsmod"
            bridge = kit.runtime(bin_dir,lab/"Lua/Сборка",run/"Packages")
            plan = cli(bin_dir,"plan","--stand",CLIENT,"--available",core,"--available",bridge,pkg)
            atomic(run/"plan.json",json_bytes(plan))
            receipt = cli(bin_dir,"apply","--stand",CLIENT,"--profile",profile,"--plan",run/"plan.json",core,bridge,pkg)
            atomic(run/"apply.json",json_bytes(receipt))
        leg = run_client(run,"mod",fixture,settings,190)
    finally:
        try:
            if mode=="lua" and not idle(profile):
                atomic(run/"rollback.json",json_bytes(cli(bin_dir,"rollback","--stand",CLIENT,"--profile",profile)))
        finally:
            restore_trial()
        if snapshot()!=before or not idle(profile): raise RuntimeError("Stand or player state changed")
        record["restored"]=True
        atomic(run/"transition.json",json_bytes(record))
        print("Restored plugins, saves, cloud index",flush=True)
    u = (leg/"Unity.log").read_text(errors="replace")
    b = (leg/"BepInEx.log").read_text(errors="replace")
    print("Unity + interop",[(s.count("at MapPlayComponent.GetLoadMapPlayComponent"),s.count("at TMPro.TMP_SubMeshUI.UpdateMaterial")) for s in (u,b)],flush=True)
    assert "TRANSITION shift" in u and "SVS dialogue route completed" in u and "TRANSITION observer error" not in u
    assert "ready 101001" in (leg/"observe.txt").read_text(encoding="utf-8-sig")
    assert ("transition_enter" in b)==(mode=="lua") and "lua.error" not in b

if __name__=="__main__":
    if not __debug__: raise RuntimeError("Run with assertions enabled")
    with (WORK/"battle.lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        for arg in sys.argv[1:]:
            mode,delay,variant=arg.split(":")
            trial(mode,int(delay),variant)
