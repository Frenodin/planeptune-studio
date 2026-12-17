"""Report for three independent -CameraPan runs. Source PNGs stay unchanged."""
import json
import sys
import shutil
from pathlib import Path
import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"fixtures"))
from graphics_report import collect

def inspect_run(root,label,scale,strength):
    batch=sorted((root/'Bench').glob('*-'+label))[-1]
    result,_=collect([batch],profile_only=True)
    logs=Path(next(r for r in result['runs'] if r['phase']=='active')['logs'])
    config=json.loads((logs/'manager-settings.json').read_text(encoding="utf-8-sig"))
    assert [int(config.get(k,0)) for k in ('GraphicsScale','GraphicsFsr','GraphicsRcas','GraphicsShadow','GraphicsMsaa','GraphicsAA','GraphicsFps')]==[scale,int(scale<100),strength,60,1,2,240]
    pan=np.loadtxt(logs/'clock.tsv.pan')
    perf=result['summary']['active']
    assert len(pan)==perf['frames']+1 and np.all(np.diff(pan[:,0])==1)
    assert np.min(pan[:,1])<-13.99 and np.max(pan[:,1])>13.99
    assert np.count_nonzero((pan[1:,1]>0)&(pan[:-1,1]<=0))==4
    local=[]
    for i in range(5):
        png=logs/f'clock.tsv.view{i}.png'
        with Image.open(png) as frame:
            assert frame.size==(2560,1440)
            # Fixed central rock face above the party, clear of HUD and diagnostic pixels.
            sample=np.array(frame.crop((480,190,1260,510)).convert('L'),dtype=np.float32)
            local.append(sample)
        shutil.copyfile(png,root/f'{label}{i}.png')
    result['packages']=json.loads((batch/'profile.json').read_text(encoding='utf-8-sig'))
    result['settings']=config
    return result,np.stack(local)

def main(root):
    report={}
    for label,scale,strength in [('native',100,0),('easu',67,0),('rcas',67,50)]:
        obj,pixels=inspect_run(root,label,scale,strength)
        if label=='native':
            reference=pixels
        else:
            assert obj['scene']==report['native']['scene']
            assert obj['packages']==report['native']['packages']
        contrast=np.mean([np.mean(np.abs(np.diff(pixels,axis=k))) for k in (1,2)])
        obj['contrast']=float(contrast)
        obj['mae']=float(np.mean(np.abs(pixels-reference)))
        report[label]=obj
        stats=obj['summary']['active']
        print(label,*(round(stats[k],3) for k in ('fps','p95','p99','gpu_pct','gpu_busy_ms_per_frame')),obj['contrast'],obj['mae'])
    (root/'comparison.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    template=Path(__file__).with_name('compare.html').read_text(encoding='utf-8')
    summary={k:{**v['summary']['active'],'contrast':v['contrast'],'mae':v['mae']} for k,v in report.items()}
    (root/'comparison.html').write_text(template.replace('/*METRICS*/',json.dumps(summary)),encoding='utf-8')

if __name__=='__main__':
    main(Path(sys.argv[1]))
