"""Exercise the actual JSON-line protocol, including debugger handshakes."""
import json,sys,subprocess,statistics,time
from pathlib import Path
worker=Path(sys.argv[1])
with subprocess.Popen([worker],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding="utf-8") as p:
    def send(text):
        p.stdin.write(text+"\n")
        p.stdin.flush()
        return json.loads(p.stdout.readline())
    def ask(source,mode="run",**kwargs):
        return send(json.dumps(dict(protocol=1,mode=mode,source=source,event="field.enter",
            data={"map":108001},world={"enemy":{"110":{"hp":288}}},**kwargs),ensure_ascii=False))
    result=ask('error("never")',"check")
    assert result=={"checked":True,"version":"Lua 5.4","ok":True},result
    print(result)
    src="""svs.on("field.enter",function(e)
    local hp=svs.enemy.get(110).hp
    svs.log("Слайну",hp)
    svs.state.set("visit", (svs.state.get("visit") or 0)+1)
    svs.ui.notify("Карта "..e.map)
end)"""
    first=ask(src,"debug",breakpoints=[2])
    assert first["paused"] and first["line"]==2 and first["variables"]["saved"]=={}
    step=send("step")
    assert step["paused"] and step["line"]==3 and {"name":"hp","value":"288"} in step["variables"]["locals"]
    result=send("continue")
    assert result["ok"] and result["commands"]==[{"op":"ui.notify","args":["Карта 108001"]}] and result["logs"]==["Слайну 288"],result
    print(result)
    assert ask(src,"debug",breakpoints=[4])["line"]==4
    assert not send("stop")["ok"]
    for bad in ["local x =\nend","while true do end","os.execute('')","io.open('')","return require('os')","string.rep('x',10*1024*1024)","svs.state.set('x',1);error('rollback')","svs.ui.notify('a');error('rollback')"]:
        result=ask(bad)
        assert not result["ok"] and not ("state" in result or "commands" in result),result
        print("Rejected",result["line"],result["error"].splitlines()[0])
    assert not send("{}")["ok"]
    values=[]
    for i in range(500):
        start=time.perf_counter_ns()
        v=ask(src,state={"visit":i})
        assert v["state"]=={"visit":i+1}
        values.append((time.perf_counter_ns()-start)/1000)
    print("Roundtrip us, n=500, p50 %.1f p95 %.1f max %.1f"%(statistics.median(values),sorted(values)[474],max(values)))
    p.stdin.close()
    assert p.wait(timeout=3)==0
