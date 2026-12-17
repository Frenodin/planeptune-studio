import sys,json,msvcrt
from pathlib import Path
from catalog import game_assets
from map_export import export_map
from stand import SOURCE,MANAGER
from battle import run_client,files
from stand import CLIENT,FIXTURE,WORK,prepare,DEFAULT_WORK
from editor import atomic,json_bytes,sha,cli
r=Path(sys.argv[1]).resolve()
r.mkdir(parents=True,exist_ok=False)
bin=MANAGER/"gui/bin"
plugins=CLIENT/'BepInEx/plugins'
audit=plugins/'SvsRouteAudit.dll'
slot=CLIENT/'test-saves-benchmark'
fixture=json.loads((FIXTURE/'Sources/stock-slot.json').read_text('utf-8-sig'))
def state():
    cloud=Path(fixture['remote_path'])
    return dict(plugins=files(plugins,'*'),config=files(CLIENT/'BepInEx/config','*'),
                saves=files(Path(fixture['real_root']),'*.sav'),cloud=sha(cloud) if cloud.exists() else None)
def save(name,data):
    atomic(r/(name+'.json'),json_bytes(data))
with (WORK/'battle.lock').open('a+b') as lock:
    lock.seek(0)
    msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    assert WORK==DEFAULT_WORK and CLIENT.is_dir() and not slot.exists() and not (r/'mod').exists()
    prepare()
    previous=WORK/'profile/transaction.json'
    if previous.exists():
        assert (previous.parent/'transactions'/json.loads(previous.read_text())['transaction']/'rolled_back').exists()
    before=state()
    assert set(before['plugins'])=={'SvsFix.dll','SvsStandSaves.dll','SvsRouteAudit.dll'}
    assert sha(plugins/'SvsStandSaves.dll')==next(p['sha256'] for p in fixture['plugins'] if p['file']=='SvsStandSaves.dll')
    project=WORK/'Проверки окна/20261211T234418927Z/Maps/108001.svsmap.json'
    with game_assets(SOURCE) as assets:
        package=export_map(assets,project,bin,108001,r/'Packages')
    archives=[Path(package[k]) for k in ('runtime','archive')]
    assert package["count"]==3
    plan=cli(bin,'plan','--stand',CLIENT,*archives)
    assert len(plan['steps'])==2 and all(f['action']=='create' for s in plan['steps'] for f in s['files'])
    print('Ready',CLIENT,flush=True)
    if sys.argv[2:]!=['--enter']:sys.exit(0)
    profile=r/'profile'
    profile.mkdir()
    original=audit.read_bytes()
    atomic(r/'original-audit.dll',original)
    save('plan',plan)
    try:
        atomic(audit,(WORK/'Runs/20261211T235725Z-map112-111-078d0/SvsRouteAudit.dll').read_bytes())
        applied=cli(bin,'apply','--stand',CLIENT,'--profile',profile,'--plan',r/'plan.json',*archives)
        save('apply',applied)
        for step in plan['steps']:
            for f in step['files']:
                assert sha(CLIENT/f['path'])==f['sha256']
        atomic(r/'108001.json',(plugins/'StudioMapTransforms/Maps/108001.json').read_bytes())
        print('Verified both installed files. Starting once.',flush=True)
        run_client(r,'mod',fixture,dict(SVS_AUDIT_CREATURE='1',SVS_AUDIT_ENEMY_SOURCE='112',SVS_AUDIT_HERO_SOURCE='',
           SVS_AUDIT_CREATURE_ID='112',SVS_AUDIT_PLACEMENT='1',SVS_AUDIT_PLACEMENT_MAP='108001',
           SVS_AUDIT_PLACEMENT_BATTLE='0',SVS_AUDIT_PLACEMENT_LOCATOR='3',SVS_AUDIT_PLACEMENT_SOLO='0',
           SVS_AUDIT_MAP_INSTANCES='1'),150)
    finally:
        try:
            if (profile/'transaction.json').exists():
                save('rollback',cli(bin,'rollback','--stand',CLIENT,'--profile',profile))
        finally:
            atomic(audit,original)
            after=state()
            checks={k:before[k]==after[k] for k in before}
            checks['slotReturned']=not slot.exists()
            save('restore',checks)
            print(checks,flush=True)
            assert all(checks.values())

"""Compare both phases of the one-entry tower probe against the shipped map coordinates."""
import csv,json,math
from pathlib import Path
base=r
rows=list(csv.DictReader((base/'mod/quest-events.tsv').open(encoding='utf-8-sig'),delimiter='\t'))
def ev(name):
    return [dict(pair.split('=',1) for pair in rec['value'].split('|') if '=' in pair) for rec in rows if rec['event']==name]
def vec(s):
    return list(map(float,s.split(',')))
changes=json.loads((base/'108001.json').read_text('utf-8-sig'))['changes']
added={c['slot']+1:c for c in changes if c['action']=='add'}
slots=sorted(({int(i['pin']) for i in ev('tower.slot')}-{c['slot']+1 for c in changes if c['action']=='remove'}) | set(added))
assert slots==[1,3,4,5]
assert len(ev("battle.start"))==1 and len(ev("tower.start"))==1
seen={x['unit']:x for x in ev('tower.body')}
init={x['unit']:x for x in ev('tower.init')}
links=ev('tower.link')
assert len(links)==len(seen)==len(set(x['instance'] for x in seen.values()))==4
assert all(x['id']=='112' and x['active']=='True' for x in seen.values())
native=vec(seen[links[0]['unit']]['lossy'])
result=[]
for slot,l in zip(slots,links,strict=True):
    uid=l['unit']
    obs=seen[uid]
    initial=init[uid]
    assert initial['instance']==obs['instance']
    target=added[slot]['position'] if slot in added else {1:[-31.375,8,-13.068],3:[-33.352,8,-9.858]}[slot]
    scale=added[slot]['scale'] if slot in added else [1]*3
    record=dict(slot=slot,unit=uid,modelID=obs['instance'],model=obs['model'],gameID=int(obs['id']),expected=target,link=vec(l['world']),expectedScale=scale)
    for name,row in [('init',initial),('active',obs)]:
        pos=vec(row['modelWorld'])
        relative=[v/b for v,b in zip(vec(row['lossy']),native)]
        error=max(math.dist(pos,target),math.dist(vec(row['position']),target))
        record[name]=dict(position=pos,error=error,absoluteScale=vec(row['lossy']),relativeScale=relative,
                          positionOK=error<.001,scaleOK=math.dist(scale,relative)<.001)
        print(slot,name,pos,round(error,6),relative)
    result.append(record)
checks=json.loads((base/'restore.json').read_text('utf-8-sig'))
passed=all(checks.values()) and all(x[t]['positionOK'] and x[t]['scaleOK'] for x in result for t in ('init','active'))
report=dict(map=108001,locator=3,variant=0,route='Test request with original first formation. Story eligibility not met on seed save.',battleEntries=len(ev('battle.start')),observedAfterSeconds=ev('tower.main')[0]['elapsed'],requestedCount=len(ev('tower.slot')),activeCount=len(seen),models=result,restored=checks,packages=[s['archive_sha256'] for s in json.loads((base/'plan.json').read_text('utf-8-sig'))['steps']],passed=passed)
(base/'result.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
assert passed and report['battleEntries']==1 and any(x['expectedScale']==[1.3]*3 for x in result),report['restored']
