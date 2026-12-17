"""Acceptance by independent game state and Lua callbacks, never by registration alone."""
from pathlib import Path
import hashlib,json,re,sys,zipfile
lab=Path(sys.argv[1])
api=json.loads((Path(__file__).parents[1]/"SDK/API.json").read_bytes())
want=set(api["events"])|{x for x,_ in api["actions"]}
proof={}
runs={}
problems=[]
def check(name,actions,events,states,lines=(),extra=None):
    pointer=lab/f"live-{name}.txt"
    if not pointer.exists():
        problems.append(f"{name} missing");return
    run=Path(pointer.read_text("utf-8-sig"))
    case=run/"mod"
    def read(path):
        return path.read_text("utf-8-sig",errors="replace") if path.is_file() else ""
    log=read(case/"BepInEx.log")
    observed=read(case/"observe.txt")
    launch="".join(read(p) for p in lab.glob(f"live-{name}*.log") if str(run) in read(p))
    if str(run) not in launch or "rollback, plugins, player saves and cloud index OK" not in launch or not (run/"rollback.json").is_file() or " done" not in observed:
        problems.append(name+" incomplete run, rollback or observation")
    issues=[l for l in log.splitlines() if re.search(r"svs\.lua\|lua\.(error|invalid|limit|stale)\||\[Error.*Planeptune Lua",l)]
    if issues:problems.extend(issues[:6])
    if "SVS dialogue failed" in read(case/"Unity.log"):problems.append(name+" observer failed")
    for record in states:
        if record not in observed:problems.append(f"{name} missing game observation {record}")
    for record in lines:
        if record not in log:problems.append(f"{name} missing log {record}")
    if extra:extra(case,log,observed)
    for action in actions.split():
        if "|lua.action|local.lua.probe|"+action+"\n" not in log:problems.append(name+" no "+action)
        else:proof[action]=name
    for event in events.split():
        if "|lua.done|local.lua.probe|"+event+"|" not in log or "|EV "+event+" " not in log:problems.append(name+" no "+event)
        else:proof[event]=name
    package,=(run/"Packages").glob("local.svs.studio.lua-*.svsmod")
    with zipfile.ZipFile(package) as z:
        binaries={Path(path).name:hashlib.sha256(z.read(path)).hexdigest() for path in z.namelist() if path.startswith("payload/")}
    runs[name]=dict(run=run.name,files=binaries)
def check_field(case,log,text):
    angles=[float(x.replace(",",".")) for x in re.findall(r" render ([\d.,]+)",text)]
    if not angles or min(angles)>.1 or angles[0]<10 or not any(abs(v-angles[0])<1 for v in angles[angles.index(min(angles))+1:]):problems.append("camera not aimed or restored")
    for shot in ("line.png","notify.png"):
        if not (case/shot).is_file() or (case/shot).stat().st_size<10000:problems.append("no "+shot)
    if log.count("|EV field.leave - 101001")!=1:problems.append("field.leave count")
def check_scene(case,log,text):
    line=re.search(r"^\S+ text (Ой.+)$",text,re.M)
    if not line or log.count("|text "+line[1]+" Рам\n")!=1:problems.append("dialogue content or duplicate")
def check_battle(case,log,text):
    if re.findall(r"^\S+ use (\d+)$",text,re.M)!=re.findall(r"\|EV skill.used (\d+) ",log):
        problems.append("skill notifications differ from actual uses")
    if "field.battle.end\tVICTORY;" not in (case/"quest-events.tsv").read_text("utf-8-sig"):
        problems.append("no victory on field return")
    for ev in ("battle.start","battle.end"):
        if log.count("|EV "+ev+" ")!=1:problems.append(ev+" count")
    if not re.search(r"body \(16\.14, .*unit \(16\.14, .*model \(16\.14, .* hp 260",text):problems.append("enemy movement")
    if "combat.main\t11|101001|1|7310;" not in (case/"quest-events.tsv").read_text("utf-8-sig"):problems.append("not solo")
    if not re.search(r"EV form.changed 5 - - hdd.*EV form.changed 5 - - normal",log,re.S):problems.append("no HDD return")
    if not re.search(r"EV skill.used (\d+) .*? 5 -\n",log):problems.append("missing player skill")
    hit=re.search(r"\|hit 5 7310 1 0 1 (\d+)\n",log)
    if not hit or "|EV skill.used "+hit[1]+" " not in log or "use "+hit[1]+"\n" not in text:problems.append("skill or applied damage mismatch")
    sequence=[log.find("|"+term) for term in ("begin 101001 true","EV skill.used ","hit 5 7310 ","end 101001 false VICTORY")]
    if min(sequence)<0 or sequence!=sorted(sequence):problems.append("wrong battle event order")
check("forest","trigger.enable object.move dialogue.say animation.play camera.focus effect.play sound.play ui.notify message.send",
      "game.start field.enter field.leave timer trigger.enter trigger.leave hero.changed message",
      ["ready 101001","switch True (23.55, 0.00, 3.17) @ (23.55, 0.00, 3.17)","clip 10021_DG_StnbyMotion_Start_C0500","playing GameEffectHandle (0.00, 1.00, -40.00)","sound DUNGEON_SWITCH","change True","player 7","world True"],
      ["switch 22.55 false","switch 23.55 true","EV trigger.enter 10000001 101001","EV trigger.leave 10000001 101001","EV hero.changed 7 ","EV field.enter - 101001","EV message - - - - - - echo","local.receiver|received local.lua.probe test payload"],check_field)
check("town","hero.stat hero.heal inventory.give skill.learn quest.start","inventory.changed quest.changed",
      ["player 5 HP 366 STR 18 trans False stock 0","player 5 HP 354 STR 25","player 5 HP 364 STR 25 trans False stock 1","learned 5001 False","learned 5001 True","accepted 1190 False","accepted 1190 True"],["EV inventory.changed 200502 ","EV quest.changed 1190 "])
check("npc","npc.move","npc.interact",["npc 1 RpgUnitNpcModel (-93.58","npc 1 RpgUnitNpcModel (-93.08","model (-93.08"],["EV npc.interact 2300 107001 21000401"])
check("scene","","dialogue.line",["adv True","text Ой"],["|text Ой"],check_scene)
check("treasure","","object.interact",["ready 108001"],["EV object.interact 11000003 108001","interact treasure 3 MapLocator_TREASURE_3"])
check("battle","enemy.move battle.hp battle.damage form.set","battle.start enemy.spawn skill.used battle.hit battle.end form.changed",
      ["enemy 7310 level 1 hp 288","enemy 7310 level 1 hp 260","enemy 7310 level 1 hp 243","hp 243 form True","hp 1 form False","enemy 7310 level 1 hp 0","closed VICTORY"],
      ["EV enemy.spawn 7310 101001","EV form.changed 5 - - hdd","EV form.changed 5 - - normal","begin 101001 true","end 101001 false VICTORY"],check_battle)
if len({tuple(sorted(data["files"].items())) for data in runs.values()})!=1:problems.append("different runtime builds")
if set(proof)!=want:problems.append("missing "+str(want-set(proof)))
print(len(proof),"/",len(want))
print("\n".join(problems))
(lab/"live-matrix.json").write_text(json.dumps(dict(runs=runs,evidence=proof,issues=problems),ensure_ascii=False,indent=2),encoding="utf-8")
sys.exit(int(bool(problems)))
