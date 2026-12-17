import sys
import json
import subprocess
from pathlib import Path
manager=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(manager/"fixtures"))
from pack75 import digest, json_bytes, stored_zip

folder=Path(sys.argv[1])
dll=(folder/"build/SvsFieldShadows.dll").read_bytes()
path="BepInEx/plugins/SvsFieldShadows/SvsFieldShadows.dll"
m=dict(format=1,id="local.svs.fieldshadows",version="1.0.0",game_build="11797782",sdk_api=1,
       dependencies=[dict(id="local.svs.extender",version=">=1.0.0 <2.0.0")],conflicts=[],
       files=[dict(path=path,kind="plugin",size=len(dll),sha256=digest(dll))])
archive=folder/"local.svs.fieldshadows-1.0.0.svsmod"
data=stored_zip([("manifest.json",json_bytes(m)),("payload/"+path,dll)])
if archive.exists() and archive.read_bytes()!=data:
    raise ValueError("Version already built, use a fresh output directory")
archive.write_bytes(data)
extender=manager/"build/Studio/SDK/Runtime/local.svs.extender-1.0.0.svsmod"
receipt=subprocess.check_output([manager/"build/Studio/svs-mod-manager.exe","verify",extender,archive])
(folder/"verification.json").write_bytes(receipt)
print(archive.name,digest(data))

