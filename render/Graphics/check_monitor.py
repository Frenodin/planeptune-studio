"""Check an isolated stand recording, independently of WPF and its report reader."""
import csv
import json
import sys
from pathlib import Path

def check(root):
    settings=json.loads((root/'manager-settings.json').read_text(encoding="utf-8-sig"))
    events=(root/'BepInEx.log').read_text(encoding="utf-8-sig")
    csvs=list((root/'Performance').glob("SVS-*.csv"))
    show,record=(settings.get("Monitor"+s)=="1" for s in ("Overlay","Record"))
    assert len(csvs)==int(record),csvs
    if not (show or record):
        assert "monitor.active" not in events
        return
    assert f"monitor.active|overlay={show}|record={record}" in events
    assert not any(t in events for t in ("monitor.failed","monitor.hud-error","monitor.inactive"))
    if not record:return
    with csvs[0].open(encoding='utf-8-sig') as file:
        data=list(csv.DictReader(file))
    assert data and all(float(b["elapsed_s"])>float(a["elapsed_s"]) for a,b in zip(data,data[1:]))
    for row in data:
        duration=float(row['duration_s'])
        n=int(row['frames'])
        assert n>0 and duration>=.5
        assert abs(float(row['fps'])-n/duration)<.001+n*0.000003
        assert abs(float(row['frame_ms'])-1000*duration/n)<.0011
        assert float(row['worst_ms'])+.001>=float(row['frame_ms'])
        assert all(not row[k] or 0<=float(row[k])<=100 for k in ('cpu_pct','gpu_3d_pct'))
        assert float(row['ram_mib'])>0 and (not row['vram_mib'] or float(row['vram_mib'])>=0)
    def summary(samples):
        seconds=sum(float(r['duration_s']) for r in samples)
        frames=sum(int(r['frames']) for r in samples)
        def mean(key):
            values=[(float(r[key]),float(r['duration_s'])) for r in samples if r[key]]
            return sum(x*t for x,t in values)/sum(t for _,t in values) if values else None
        return dict(samples=len(samples),frames=frames,seconds=seconds,fps=frames/seconds,
                    frame_ms=1000*seconds/frames,worst_ms=max(float(r['worst_ms']) for r in samples),
                    cpu=mean('cpu_pct'),gpu=mean('gpu_3d_pct'),
                    ram_mib=max(float(r['ram_mib']) for r in samples),
                    vram_mib=max((float(r['vram_mib']) for r in samples if r['vram_mib']),default=None))
    result={name:summary([r for r in data if r['phase']==name]) for name in sorted(set(r['phase'] for r in data))}
    assert 'field' in result
    if (root/'clock.tsv.battle').exists():
        assert 'battle' in result
        assert any(r['phase']=='field' for r in data[next(i for i,r in enumerate(data) if r['phase']=='battle'):])
    (root/'monitor-summary.json').write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf-8')
    print(csvs[0].name,len(data),"samples",sum(s['frames'] for s in result.values()),"frames")
    for mode,s in result.items():
        print(mode,*(round(x,2) if isinstance(x,float) else x for x in s.values()))

if __name__=="__main__":
    check(Path(sys.argv[1]))
