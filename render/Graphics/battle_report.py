"""Validate the isolated graphics transition and summarize short QPC windows."""
import json
import sys
import re
from pathlib import Path
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"fixtures"))
from graphics_report import rows, stats, require

def measure(logs,phase):
    raw=rows(logs/"metrics.csv")
    hz=raw[0]["frequency"]
    frames=rows(logs/("clock.tsv."+phase))
    require(all(b["frame"]==a["frame"]+1 for a,b in zip(frames,frames[1:])), "Skipped frame")
    intervals=[(b["ticks"]-a["ticks"])*1000/hz for a,b in zip(frames,frames[1:])]
    require(min(intervals)>0 and 2000<=sum(intervals)<2300,"Incomplete short sample")
    inside=[s for s in raw if frames[0]["ticks"]<=s["ticks"]<=frames[-1]["ticks"]]
    samples=[dict(b,ms=(b["ticks"]-a["ticks"])*1000/hz,cpu_ms=b["cpu_ms"]-a["cpu_ms"])
             for a,b in zip(inside,inside[1:])]
    require(sum(s["ms"] for s in samples)>1300 and all(0<s["ms"]<500 and
            0<=s["gpu_3d"]<=101 and s["dedicated"]>0 for s in samples),"Invalid PDH window")
    return stats(intervals,[samples],raw[0]["threads"])

def compare(logs,proof):
    def read(name):
        return (logs/name).read_text(encoding="utf-8-sig")
    trace=read("clock.tsv.combat")
    events=read("BepInEx.log")
    settings=json.loads(read("manager-settings.json"))
    require("visuals=Rouge.Visual,Shinku.Visual" in trace and "enemy=110 level=1" in trace,"Wrong participants")
    require("graphics.disabled" not in events and "graphics.fsr-fallback" not in events,"Graphics unavailable")
    result=dict(logs=str(logs),observations=trace.splitlines(),diagnostics=proof)
    require("arena count=1 set=110" in trace and "hp=288 max=288" in trace,"Expected one weak Dogoo")
    require(sorted(re.findall(r"^player=(\d+) ",trace,re.M))==["12","14"],"Unexpected fighters")
    require(re.search(r"^active\tbegin\t\d+\t14\+14\+12\+?\t",read("clock.tsv.scene"),re.M),"Unexpected party")
    switches=re.findall(r"graphics\.(?:applied|restored)\|[^\r\n]+",events)
    expected=[]
    for mode,prefix,phase,png in [("field","","active","party.png"),("battle","Battle","battle","clock.tsv.battle.png")]:
        def value(key):
            return int(settings.get(prefix+"Graphics"+key,0))
        fsr=value("Fsr")==1 and 0<value("Scale")<100
        sharp=value("Rcas") if fsr else 0
        if any(value(k) for k in ("Scale","Shadow","Msaa","AA","Fps")):
            expected.extend([(mode,"applied"),(mode,"restored")])
            if mode=="battle" and expected[0][0]=="field":
                expected.extend([("field","applied"),("field","restored")])
            require(any("graphics.applied|" in s and "mode="+mode in s and
                        f"easu={fsr}|rcas={sharp}|" in s for s in switches),mode+" shader state")
        for shot in ([png] if prefix else [png,"clock.tsv.return.png"]):
            with Image.open(logs/shot) as frame:
                result["resolution"]=frame.size
                for x,color,enabled in [(4,(255,0,255),fsr),(16,(0,255,255),sharp>0)]:
                    require((frame.getpixel((x,4))[:3]==color)==(proof and enabled),shot+" shader marker")
        snapshots=("battle ","battle_end ") if prefix else ("field_return ",)
        for tag in snapshots:
            line=next(s for s in trace.splitlines() if s.startswith(tag))
            observed=dict(x.split("=",1) for x in line.split() if "=" in x)
            for key in ("Scale","Shadow","Msaa","Fps"):
                if value(key):
                    require(float(observed[key.lower()])==value(key)/(100 if key=="Scale" else 1),line)
            if value("AA"):
                require(observed["aa"]==["","None","SubpixelMorphologicalAntiAliasing"][value("AA")],line)
            if value("Fps"):
                require(observed["vsync"]=="0",line)
        result[mode]=measure(logs,phase)
    remaining=iter(switches)
    for mode,event in expected:
        require(any("mode="+mode in s and "graphics."+event+"|" in s for s in remaining),mode+" "+event)
    result["switches"]=switches
    (logs/"battle-summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    print("FPS",*(round(result[mode]["fps"],2) for mode in ("field","battle")))

if __name__=="__main__":
    compare(Path(sys.argv[1]),"--proof" in sys.argv[2:])
