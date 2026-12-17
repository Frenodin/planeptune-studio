"""Audit authored examples against a built worker. Run from the source tree."""
import argparse
import copy
import json
from pathlib import Path
import re
import subprocess
import tempfile

from example_library import examples, ROOT
from generate_guide import BASIC, generate
import lua_package as kit


def signatures(schema):
    methods = dict(BASIC)
    methods.update({name + ".get": "u" for name in schema["domains"]})
    for section in ("actions", "functions"):
        methods.update(schema[section])
    return {"svs." + k: v for k,v in methods.items()}


def stale(rows, old, new):
    before, after = signatures(old), signatures(new)
    events = set(new["events"])
    problems = []
    for row in rows:
        if row["kind"] != 0:
            continue
        code = row["code"]
        names = set(re.findall(r"\b(svs(?:\.\w+)+)\s*\(",code))
        bad = sorted(k for k in names if k not in after or before.get(k) != after.get(k))
        hooks = set(re.findall(r"""svs\.on\(\s*["']([^"']+)""", code))
        bad.extend(sorted((hooks | {row["event"]}) - events))
        if bad:
            problems.append(f'{row["index"]:02} {row["title"][0]} · {", ".join(bad)}')
    return problems


def check(bin_dir, export):
    worker = bin_dir/"svs-lua.exe"
    def call(**kw):
        raw = kit.encode(dict(protocol=1, **kw))+b"\n"
        proc = subprocess.run([worker], input=raw, capture_output=True, timeout=10, check=True)
        result = json.loads(proc.stdout)
        if not result.get("ok"):
            raise ValueError(result.get("error"))
        return result

    schema = call(mode="api", source="")
    expected = json.loads((ROOT/"SDK/API.json").read_bytes())
    rows = examples()
    bad = stale(rows, expected, schema)
    if bad:
        raise ValueError("Устаревшие примеры / Stale examples\n"+"\n".join(bad))
    if schema != expected:
        raise ValueError("API changed. No literal example references affected. Review SDK/API.json.")
    print("API",kit.RUNTIME_VERSION,"· stale examples 0")
    if not export:
        return
    generate(worker,ROOT/"SDK",ROOT/"guide.txt",True)
    for file in (ROOT/"SDK").iterdir():
        if file.suffix in (".lua",".md",".json") and file.read_bytes()!=(bin_dir/"SDK/Lua"/file.name).read_bytes():
            raise ValueError(f"Stale SDK file {file.name}")
    for md in [*(bin_dir/"SDK/Lua").glob("*.md"),*(bin_dir/"SDK/Scenarios").glob("*.md")]:
        for link in re.findall(r'\]\(([^ )]+)\)',md.read_text("utf-8-sig")):
            if "://" not in link and not (md.parent/link.split("#")[0]).exists():
                raise ValueError(f"Missing link in {md.name}: {link}")
    broken=copy.deepcopy(schema)
    broken["events"].remove("enemy.spawn")
    broken["domains"].remove("enemy")
    next(pair for pair in broken["actions"] if pair[0]=="hero.heal")[1]="s"
    flagged=stale(rows,expected,broken)
    if [s[:2] for s in flagged]!=["07","21","23"]:
        raise ValueError(flagged)
    print("Negative API test ·",*flagged,sep="\n")
    data=dict(map=108001,id=110,handle=110,hero=1,enemy=110,level=1,slot=1,damage=1,seconds=0)
    world=dict(map=dict(current=dict(id=108001)),battle=dict(current=dict(active=True,seconds=0)),
               hero={"1":dict(id=1,level=1)},enemy={"110":dict(id=110,hp=288,maxHp=288,level=1)})
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        for row in rows[:40]:
            i=row["index"]
            source=row["code"]
            events=call(mode="bind",source=source,event=row["event"])["events"]
            key=f"local.lesson{i:02}"
            project=base/key
            project.mkdir()
            (project/"main.lua").write_bytes(source.encode())
            (project/"script.json").write_bytes(kit.encode(dict(id=key,version="1.0.0",enabled=True,order=0,format=1,events=events)))
            package=kit.export(bin_dir,project,base/"packages")
            checked=kit.read_package(bin_dir,package)
            if checked["source"]!=source or checked["info"]["events"]!=events:
                raise ValueError(key)
            def run(prior=None,ev=None,args=None):
                prior=prior or {}
                r=call(mode="run",source=source,event=ev or row["event"],world=world,data=args or data,
                       state=prior.get("state",{}),quests=prior.get("quests",{}))
                if not r["handled"]:raise ValueError(key)
                return r
            r=run()
            outputs=r["logs"]+[c["op"] for c in r["commands"]]
            if row["want"] not in outputs:
                raise ValueError((key,row["want"],outputs))
            if i==4:
                assert run(r,"ui.click",dict(key="tip"))["commands"]==[dict(op="ui.close",args=["tip"])]
            if i in (5,12,30):assert run(r)["commands"]==[]
            if i==15:assert run(r)["commands"]==[dict(op="inventory.give",args=[200502,1])]
            if i==28:assert run(r)["logs"]==["false"]
            if i==29:assert run(run(r))["logs"]==["2"]
            if i==36:assert run(r)["logs"]==["2"]
            if i==38:assert run(r)["state"]=={"count":3,"v":2}
            if i==39:sent=r["commands"][0]["args"]
            if i==40:
                assert sent==[key,"map","108001"]
                assert run(None,"message",dict(sender="local.lesson39",name=sent[1],value=sent[2]))["commands"]==[dict(op="ui.notify",args=["Map 108001"])]
            print(f"{i:02} · {row['event']} · {outputs} · {package.stat().st_size} B")
    print("PASS 40 bind/run/export/import")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("bin",type=Path)
    parser.add_argument("--full",action="store_true")
    args=parser.parse_args()
    check(args.bin.resolve(),args.full)
