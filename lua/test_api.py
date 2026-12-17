"""Check every event and command in a real host, SDK examples, malformed imports and snapshot cost."""
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
import time
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).parent))
from lua_package import export, read_package, encode

bin_dir=Path(sys.argv[1])
sdk=Path(__file__).parent/"SDK"
with subprocess.Popen([bin_dir/"svs-lua.exe"],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
    def call(source="",mode="run",event="field.enter",world=None,data=None):
        p.stdin.write(encode(dict(protocol=1,source=source,mode=mode,event=event,world=world or {},data=data or {"map":101001}))+b"\n")
        p.stdin.flush()
        return json.loads(p.stdout.readline())
    schema=call(mode="api")
    assert schema==json.loads((sdk/"API.json").read_text())
    for name in schema["events"]:
        result=call(f'svs.on("{name}", function(e) print(e.map) end)',event=name)
        assert result["ok"] and result["handled"] and result["logs"]==["101001"],result
    for name,sig in schema["actions"]:
        sample={"s":"key","n":1,"b":True,"i":1,"k":-1}
        args=[sample[x] for x in sig]
        if name=="ui.panel":args[3]=0
        if name=="hero.stat":args[1]="str"
        if name=="form.set":args[1]="hdd"
        if name=="message.send":args[0]="local.demo"
        def action(values):
            code="svs.on('game.start',function() svs."+name+"("+",".join(json.dumps(a) for a in values)+") end)"
            return call(code,event="game.start")
        answer=action(args)
        assert answer.get("commands")==[{"op":name,"args":args}],answer
        assert not action(args[:-1] if args else [1])["ok"]
    print(len(schema["events"]),"events",len(schema["actions"]),"commands and arity errors")
    for path in sdk.glob("*.lua"):
        ev={"dogoo":"enemy.spawn","receiver":"message"}.get(path.stem,"field.enter")
        res=call(path.read_text("utf8"),event=ev,data={"id":110,"map":108001,"handle":110,"sender":"local.sender","name":"map","value":"hello"},world={"enemy":{"110":{"hp":288}}})
        assert res["ok"] and res["handled"] and (res["commands"] or res["logs"]),res
        print(path.name,"OK")
    with TemporaryDirectory() as folder:
        tmp=Path(folder)
        project=tmp/"local.safe"
        project.mkdir()
        (project/"main.lua").write_text("error('must not run')\nsvs.on('timer',function() end)","utf8")
        (project/"script.json").write_bytes(encode(dict(format=1,id=project.name,order=0,enabled=True,events=["timer"])))
        pkg=export(bin_dir,project,tmp)
        assert "must not run" in read_package(bin_dir,pkg)["source"]
        prev=pkg.read_bytes()
        assert export(bin_dir,project,tmp).read_bytes()==prev
        pkg.write_bytes(prev.replace(b"must not run",b"incorrect!!!"))
        try:read_package(bin_dir,pkg)
        except ValueError:pass
        else:raise AssertionError("corruption")
        print("No execution on import/export. Repeated export stable. Tampering rejected")
    src="svs.on('field.enter',function(e) print(svs.map.get().id) end)"
    small={"map":{"current":{"id":101001}}}
    full={**small,"object":{str(i):dict(id=i,position=dict(x=i,y=i,z=i),name="MapLocator_"+str(i)) for i in range(512)}}
    for size,world in (("full",full),("used",small)):
        times=[]
        for i in range(300):
            start=time.perf_counter_ns()
            reply=call(src,world=world)
            assert reply["logs"]==["101001"]
            times.append((time.perf_counter_ns()-start)/1000)
        print(size,len(encode(world)),"bytes, 300 calls p50 %.1f p95 %.1f us"%(statistics.median(times),sorted(times)[284]))
    p.stdin.close()
    assert p.wait(timeout=3)==0
