"""Check the real 11797782 battle and independently recorded script callbacks."""
from pathlib import Path
import hashlib,json,re,sys

def require(test,what):
    if not test:raise ValueError(what)
def load(p):
    return json.loads(p.read_bytes())
def verify(root,case):
    run=Path((root/("live-"+case+".txt")).read_text("utf-8-sig"))
    info=load(run/"outcome.json")
    require(info['case']==case and info['settings']['SVS_AUDIT_ENEMY_SOURCE']=='110',case)
    checks=load(run/"restore.json")
    require(set(checks)=={'plugins','player','idle','trial','slot'} and all(checks.values()),"restore")
    require(load(run/"rollback.json")["status"]=="rolled_back","rollback")
    steps=load(run/"plan.json")["steps"]
    receipt=load(run/"apply.json")
    require(receipt["status"]=="applied","install")
    hashes={v["path"].split("/")[-1]:v["sha256"] for s in steps for v in s["files"]}
    require("StudioLua.dll" in hashes,"bridge")
    files={name:(run/"mod"/name).read_text('utf-8-sig',errors='replace') for name in ('quest-events.tsv','observe.txt','BepInEx.log','Unity.log')}
    events,observed,log,unity=files.values()
    require('SVS dialogue route completed' in unity and 'SVS dialogue failed' not in unity and ' done' in observed,"completion")
    require(not re.search(r"svs\.lua\|lua\.(error|invalid|limit|stale)\|",log),"Lua error")
    active,_,closing=unity.partition("SVS dialogue route completed")
    require(not re.search(r"(?m)^\w+Exception:",active),"Unity exception during test")
    cleanup=re.findall(r"(?m)^\w+Exception:.*\n.*",closing)
    if cleanup:print(case,"shutdown warning",cleanup)
    require(events.count("combat.main\t11|101001|1|7310;")==1 and re.search(r" solo (5|19) hp \d+ vs 7310 1 288\n",observed),"one level-1 Slaynu")
    lines=[line.split("|lua.log|local.lua.probe|",1)[1] for line in log.splitlines() if "|lua.log|local.lua.probe|" in line]
    def event(name,number=1):
        require(sum(x.startswith("EV "+name+" ") for x in lines)==number,name)
        require(log.count("|lua.done|local.lua.probe|"+name+"|")==number,"handler "+name)
    event("battle.start")
    require(lines.count('audit.start 101001 true')==1,"start snapshot")
    if case=="exe":
        event("skill.used")
        m=re.search(r" selected (\d+) (\d+) EXE_DRIVE\n",observed)
        require(m and " request "+m[2]+" " in observed,"EXE selection")
        hero,skill=m.groups()
        hit=re.search(r" applied "+hero+" 7310 "+skill+r" EXE_DRIVE (\d+)\n",observed)
        require(hit and 0<=int(hit[1])<288,"EXE damage")
        require(lines.count(f"audit.skill {skill} {hero} true")==1,"EXE callback")
        require(f"audit.hit {hero} 7310 {skill} 288 {hit[1]} {288-int(hit[1])}" in lines,"EXE hit")
        require("|lua.done|local.lua.probe|battle.hit|" in log,"hit handler")
        event("battle.end")
        require("closed VICTORY" in observed and "audit.end 101001 VICTORY false" in lines,"EXE cleanup")
    elif case in ("escape","loss"):
        result=case.upper()
        event("battle.end")
        require(lines.count("audit.end 101001 "+result+" false")==1,"outcome snapshot")
        require(f"result {result} link {result} fixed True" in observed,"native decision")
        if case=="escape":
            require("field.battle.end\tESCAPE;" in events and " entered True" in observed and
                    "outcome ESCAPE hp 366 foe 288" in observed,"escape to field")
        else:
            require("outcome LOSS hp 0 foe 288" in observed and re.search(r" applied 7310 5 .* 0\n",observed),"defeat after enemy attack")
    elif case=="next":
        require(log.count("|lua.action|local.lua.probe|form.set\n")==2,"form commands")
        require("audit.form 19 hdd hdd" in lines and lines.count("audit.form 19 next next")==1,"NEXT callbacks")
        require(lines.index("audit.form 19 hdd hdd")<lines.index("audit.form 19 next next"),"form order")
        base=re.search(r" form 19 True rb_373521f4aa4415910595802d5dff01eb (\d+) (\d+)",observed)
        nxt=re.search(r" form 19 True rb_71f6d5a7bd29b7dc315413b2b591acbc (\d+) (\d+)",observed)
        require(base and nxt and base.start()<nxt.start() and int(nxt[1])>int(base[1]) and int(nxt[2])>int(base[2]),"NEXT mesh and stats")
        for form,stats in [("hdd",base),("next",nxt)]:
            require(any(re.fullmatch(r"audit.tick 19 \d+ "+form+" "+stats[1]+" "+stats[2],l) for l in lines),"Lua stats "+form)
        require("hero=19 NEXT=True" in unity and "|lua.done|local.lua.probe|form.changed|" in log,"native form")
    else:raise ValueError(case)
    return dict(run=run.name,adapter=hashes["StudioLua.dll"],observer=info['observer'],checks=checks,shutdown_warnings=cleanup,
        records=[l for l in lines if l.startswith('audit.') and 'tick' not in l],observed=observed.splitlines(),
        log_hashes={k:hashlib.sha256((run/"mod"/k).read_bytes()).hexdigest() for k in files})
if __name__=="__main__":
    root=Path(sys.argv[1])
    summary={}
    for case in sys.argv[2:] or ['exe','escape','loss','next']:
        summary[case]=verify(root,case)
        print(case,summary[case]['run'],'PASS')
    if not sys.argv[2:]:
        require(len(set(row['run'] for row in summary.values()))==4,"separate runs")
        require(len(set(row['adapter'] for row in summary.values()))==1,"same runtime")
        (root/'results.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),"utf-8")
