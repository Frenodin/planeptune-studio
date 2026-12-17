"""Cross-check every distinct level in a release against a full local index audit."""
import json
from pathlib import Path
import tempfile
import zipfile
import sys
import subprocess
from package_studio import DEST,NAME,MOD,BUILD,ROOT

def run(folder):
    expected=json.loads((folder/"Maps.json").read_bytes())
    assert len(expected["scenes"])==41 and len(expected["maps"])==81
    report={}
    with tempfile.TemporaryDirectory() as work:
        with zipfile.ZipFile(DEST/(NAME+".zip")) as z:z.extractall(work)
        root=Path(work)/ROOT
        script=root/"Tools/ModManager/editor/editor.py"
        game=MOD/"Эксперименты"/BUILD/"client"
        for number,location in expected["maps"].items():
            key=location["folder"]
            if key in report:continue
            base=expected["scenes"][key]
            result=dict(map=number,ok=False)
            try:
                output=root/"scene.bin"
                child=subprocess.run([root/"EditorRuntime/python.exe","-B","-E","-s","-X","utf8",script,"detail","--map",number,
                                      "--game",game,"--output",output],capture_output=True,timeout=110,cwd=work)
                if child.returncode:raise ValueError(child.stderr.decode("utf8","replace")[-500:])
                data=json.loads(child.stdout)
                result.update(objects=data["count"],meshes=len(data["meshes"]),materials=len(data["materials"]),errors=data["errors"])
                result["ok"]=(data["count"]==base["objects"]["GameObject"] and data["components"]==base["objects"].get("MonoBehaviour",0)
                    and len(data["meshes"])==base["meshes"] and len(data["materials"])==base["materials"] and not data["errors"])
                del data
            except Exception as e:result["error"]=str(e)
            finally:output.unlink(missing_ok=True)
            print(key,result,flush=True)
            report[key]=result
            (folder/"PortableMaps.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),"utf-8")
    assert len(report)==41 and all(row["ok"] for row in report.values())

if __name__=="__main__":run(Path(sys.argv[1]))
