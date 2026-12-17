import sys
import subprocess
from pathlib import Path
manager=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(manager/"fixtures"))
from pack75 import digest, json_bytes, stored_zip

folder=Path(sys.argv[1])
m=dict(format=1,id="local.svs.graphics",version="1.5.0",game_build="11797782",sdk_api=1,
       dependencies=[],conflicts=[dict(id="local.svs.fieldshadows",version=">=1.0.0")],files=[])
payload=[]
for rel in ["build/StudioGraphics.dll","Shader/studio-fsr.bundle","Shader/ffx_a.hlsl.txt","Shader/ffx_fsr1.hlsl.txt"]:
    file=folder/rel
    data=file.read_bytes()
    plugin=file.suffix==".dll"
    path="BepInEx/plugins/StudioGraphics/"+("" if plugin else "Resources/")+file.name
    m["files"].append(dict(path=path,kind="plugin" if plugin else "resource",size=len(data),sha256=digest(data)))
    payload.append(("payload/"+path,data))
archive=folder/f"{m['id']}-{m['version']}.svsmod"
data=stored_zip([("manifest.json",json_bytes(m)),*payload])
archive.write_bytes(data)
receipt=subprocess.check_output([manager/"build/Studio/svs-mod-manager.exe","verify",archive])
(folder/"verification.json").write_bytes(receipt)
print(archive.name,digest(data))

