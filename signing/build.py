"""Build in a private staging directory. Never mutate the unsigned release or the developer's bin."""
import argparse, hashlib, io, json, os, subprocess, sys, tempfile, zipfile
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
import package_studio as pkg

def sha(b):return hashlib.sha256(b).hexdigest()
owned={"Planeptune Studio.exe","svs-lua.exe","svs-mod-manager.exe","SceneGpu.dll","Install-Studio.ps1","Test-Station.ps1",
       "AnimationPlayer/StudioAnimation.exe","AnimationPlayer/StudioAnimation_Data/Managed/Assembly-CSharp.dll"}
plugins={pkg.LUA_PACKAGE:"StudioLua.dll","local.svs.graphics-1.5.0.svsmod":"StudioGraphics.dll","local.svs.heroes-1.2.0.svsmod":"SvsHeroes.dll",
         "local.svs.extender-1.0.0.svsmod":"SvsExtender.dll"}

def write(base,name,data):
    if Path(name).is_absolute() or ":" in name or "\\" in name or ".." in name.split("/"):raise ValueError(name)
    dst=base/name
    dst.parent.mkdir(parents=True,exist_ok=True)
    dst.write_bytes(data)

def sign_tree(src,work,pin,public):
    mods=[]
    for script in ("Identity.ps1","New-TestIdentity.ps1","Sign-Mod.ps1"):
        name="SDK/Signing/"+script
        owned.add(name)
        write(src,name,(here/script).read_bytes())
    for f in src.rglob("*"):
        if not f.is_file():continue
        rel=f.relative_to(src).as_posix()
        if rel in owned or (rel.startswith("Editor/") and f.suffix==".dll"):
            write(work,rel,f.read_bytes())
        elif f.suffix==".svsmod":
            with zipfile.ZipFile(f) as z:
                dll,=[n for n in z.namelist() if n.lower().endswith(".dll")]
                if Path(dll).name!=plugins[f.name]:raise ValueError(dll)
                write(work,f.name+"/"+dll,z.read(dll))
                if f.name.startswith("local.svs.studio.lua-"):
                    write(work,f.name+"/payload/BepInEx/plugins/StudioLua/svs-lua.exe",z.read("payload/BepInEx/plugins/StudioLua/svs-lua.exe"))
                mods.append((f,dll))
    if len(mods)!=len(plugins) or not all((work/n).is_file() for n in owned):raise ValueError("Incomplete signing set")
    subprocess.run(["pwsh","-NoProfile","-File",here/"Sign-Files.ps1","-Directory",work,"-Pin",pin]+(["-PublicTrust"] if public else []),check=True)
    for file in work.rglob("*"):
        if file.is_file() and (src/file.relative_to(work)).is_file():
            (src/file.relative_to(work)).write_bytes(file.read_bytes())
    for file,dll in mods:
        data=(work/file.name/dll).read_bytes()
        buf=io.BytesIO()
        with zipfile.ZipFile(file) as z, zipfile.ZipFile(buf,"w") as out:
            doc=json.loads(z.read("manifest.json"))
            entry,=[e for e in doc["files"] if "payload/"+e["path"]==dll]
            if entry["sha256"]!=sha(z.read(dll)):raise ValueError(file)
            entry.update(sha256=sha(data),size=len(data))
            # Signed binaries are distinct releases in the content-addressed library.
            major,minor,patch=doc["version"].split(".")
            doc["version"]=f"{major}.{minor}.{int(patch)+(2 if public else 1)}"
            if file.name.startswith("local.svs.studio.lua-"):
                worker="payload/BepInEx/plugins/StudioLua/svs-lua.exe"
                entry,=[e for e in doc["files"] if "payload/"+e["path"]==worker]
                signed=(work/file.name/worker).read_bytes()
                entry.update(sha256=sha(signed),size=len(signed))
            for n in z.namelist():
                out.writestr(n,json.dumps(doc,ensure_ascii=False,indent=2).encode()+b"\n" if n=="manifest.json" else data if n==dll else signed if n.endswith("/svs-lua.exe") else z.read(n))
        file.write_bytes(buf.getvalue())
        subprocess.run(["pwsh","-NoProfile","-File",here/"Sign-Mod.ps1","-Archive",file,"-Pin",pin,"-InPlace"]+(["-PublicTrust"] if public else []),check=True)
    write(src,"trusted-mod-signers.sha256",(pin.upper()+"\n").encode("ascii"))
    for file,_ in mods:
        result=json.loads(subprocess.check_output([src/"svs-mod-manager.exe","verify-mod",file]))
        if not result["signature"]["trusted"] or result["signature"]["fingerprint"]!=pin.upper():raise ValueError(file)
    setup=src/"Tools/ModManager/editor/stand_setup.py"
    old=pkg.digest(pkg.BIN/"Editor/SvsStandSaves.dll")
    new=pkg.digest(src/"Editor/SvsStandSaves.dll")
    text=setup.read_text("utf8")
    if text.count(old)!=1 or old==new:raise ValueError("stand plugin")
    setup.write_text(text.replace('REDIRECT="'+old+'"','REDIRECT="'+new+'"').replace(
        'if sha(dest/"BepInEx/plugins/SvsStandSaves.dll")!=REDIRECT:','if sha(dest/"BepInEx/plugins/SvsStandSaves.dll") not in (REDIRECT,"'+old+'"):',1),"utf8")

def build(out,pin,public):
    if public:
        subprocess.run(["pwsh","-NoProfile","-File",here/"Check-Public.ps1","-Pin",pin],check=True)
    out.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=out) as folder:
        tmp=Path(folder)
        pkg.DEST=tmp
        pkg.package()
        with zipfile.ZipFile(tmp/(pkg.NAME+".zip")) as z:z.extractall(tmp)
        src=tmp/pkg.ROOT
        sign_tree(src,tmp/"owned",pin,public)
        name=pkg.NAME+("-public" if public else "-local")
        hashes={f.relative_to(src).as_posix():pkg.digest(f) for f in src.rglob("*") if f.is_file() and f!=src/"SHA256SUMS.txt"}
        (src/"SHA256SUMS.txt").write_bytes("".join(f"{h}  {n}\n" for n,h in sorted(hashes.items())).encode())
        archive=tmp/(name+".zip")
        with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=5,strict_timestamps=False) as z:
            for n in sorted([*hashes,"SHA256SUMS.txt"]):z.write(src/n,pkg.ROOT+"/"+n)
        with zipfile.ZipFile(archive) as z:
            for n,h in hashes.items():
                if sha(z.read(pkg.ROOT+"/"+n))!=h:raise ValueError(n)
        digest=pkg.digest(archive)
        write(tmp,"Install-Studio.ps1",(src/"Install-Studio.ps1").read_bytes())
        subprocess.run(["pwsh","-NoProfile","-File",here/"Sign-Update.ps1","-Archive",archive,"-Pin",pin]+(["-PublicTrust"] if public else []),check=True)
        for suffix in (".update.json",".update.p7s",""):
            os.replace(tmp/(archive.name+suffix),out/(archive.name+suffix))
        (out/(name+".zip.sha256")).write_text(digest+"  "+archive.name+"\n","ascii")
        for file in ("Install-Studio.ps1","Guide.md"):write(out,file,(src/file).read_bytes())
        print(archive.name,digest,len(hashes))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--pin",required=True)
    p.add_argument("--public",action="store_true")
    a=p.parse_args()
    build(a.out.resolve(),a.pin,a.public)
