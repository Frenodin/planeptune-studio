"""Exercise an extracted portable archive with no working-tree imports, game launch or persistent profile."""
from package_studio import NAME,ROOT,DEST,MOD,HERE,BUILD,digest
from pathlib import Path
import tempfile
import zipfile
import subprocess
import json
import os
import sys


def verify(gui=False):
    archive=DEST/(NAME+".zip")
    game=MOD/"Эксперименты"/BUILD/"client"
    report=dict(sha256=digest(archive),bytes=archive.stat().st_size,gameLaunched=False)
    assert report["sha256"]==archive.with_suffix(".zip.sha256").read_text().split()[0]
    with tempfile.TemporaryDirectory() as work:
        root=Path(work)/ROOT
        with zipfile.ZipFile(archive) as z:z.extractall(work)
        sums=(root/"SHA256SUMS.txt").read_text("utf-8").splitlines()
        for row in sums:
            value,path=row.split("  ",1)
            assert digest(root/path)==value,path
        index=root/"UserData/Cache"/BUILD/"index.sqlite"
        assert not index.exists() and not list(root.rglob("*-portraits.png"))
        report.update(files=len(sums),localIndex=True)
        print("SHA256",report,flush=True)
        if gui:
            output=subprocess.check_output(["pwsh","-NoProfile","-File",HERE/"gui/Test-GameEditor.ps1","-GuiDirectory",root,"-Detail"],
                cwd=HERE,env=dict(os.environ,SVS_HUB_TEST="1"))
            report["gui"]=output.decode("utf8").strip().splitlines()[-1]
            print(report["gui"],flush=True)
        else:
            tool=root/"EditorRuntime/python.exe"
            script=root/"Tools/ModManager/editor/editor.py"
            def run(verb,*args,req=None):
                child=subprocess.run([tool,"-E","-s","-B","-X","utf8",script,verb,"--game",game,"--bin",root,*args],
                    cwd=work,capture_output=True,input=json.dumps(req).encode(),timeout=1800 if verb=="catalog" else 100)
                if child.returncode:raise ValueError(verb+" "+child.stderr.decode("utf8","replace")[-2000:])
                return json.loads(child.stdout)
            report["records"]=len(run("catalog")["records"])
            report["index"]=index.stat().st_size
            assert report["records"]==2218
            print("catalog",report["records"],flush=True)
            scene=run("detail","--map","108001","--output",root/"tower.bin")
            report.update(nodes=scene["count"],meshes=len(scene["meshes"]),map=scene["map"],errors=scene["errors"])
            print("map",str(report)[-400:],flush=True)
            assert report["nodes"]==9827 and report["meshes"] and not scene["errors"]
            result=run("build","--project",script.with_name("Две встречи — Слайну.svsproject.json"))
            report["packages"]=[Path(p).name for p in result["files"]]
            assert len(report["packages"])==3
            print("export",report["packages"],flush=True)
    (DEST/(NAME+(".gui" if gui else ".checks")+".json")).write_text(json.dumps(report,indent=2,ensure_ascii=False),"utf8")


if __name__=="__main__":verify("--gui" in sys.argv)
