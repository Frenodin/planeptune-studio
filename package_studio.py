"""Build the portable Windows release from a tested gui/bin. No game client or private project files."""
import hashlib,json,re
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import zipfile
import os
import shutil
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from lua import lua_package
import release_notices
import portable_unity as unity
import runtime_audit

HERE=Path(__file__).resolve().parent
MOD=HERE.parents[1]
BIN=HERE/"gui/bin"
BUILD="11797782"
DEST=MOD/"Релизы"
NAME="Planeptune-Studio-0.1-"+BUILD+"-win-x64"
ROOT="Planeptune Studio"
LUA_PACKAGE=f"{lua_package.RUNTIME}-{lua_package.RUNTIME_VERSION}.svsmod"


def check_runtime():
    exe=(BIN/"Planeptune Studio.exe").read_bytes()
    if any(label in exe for label in (b"Menu.Hero.",b"Menu.Stat.")):
        raise ValueError("Rebuild Studio without embedded game portraits and status icons")
    if json.loads((HERE/"lua/SDK/Guide.json").read_bytes())["version"] != lua_package.RUNTIME_VERSION:
        raise ValueError("Lua guide and runtime versions differ")
    if digest(BIN/"Editor/lua_package.py")!=digest(HERE/"lua/lua_package.py"):
        raise ValueError("Rebuild the Lua editor")
    with zipfile.ZipFile(BIN/"SDK/Runtime"/LUA_PACKAGE) as z:
        info=json.loads(z.read("manifest.json"))
        if (info["id"]!=lua_package.RUNTIME or info["version"]!=lua_package.RUNTIME_VERSION
                or z.read("payload/"+lua_package.PREFIX+"svs-lua.exe")!=(BIN/"svs-lua.exe").read_bytes()):
            raise ValueError("Inconsistent Lua runtime")



def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def resource_checks(source,target):
    # Only the relative container allow-list and known digests, no Unity object or CRI tables.
    import contextlib
    with contextlib.closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True)) as db:
        rows=list(db.execute("select path,sha256 from containers where status='ok' order by id"))
    if not rows or any(len(h)!=64 or Path(p).is_absolute() or ".." in Path(p).parts for p,h in rows):
        raise ValueError("Resource checks")
    target.write_text(json.dumps(rows,separators=(",",":")),"utf8")


def package(*,external_media=False):
    output = DEST/"Core" if external_media else DEST
    output.mkdir(parents=True,exist_ok=True)
    target=output/(NAME+("-Core" if external_media else "")+".zip")
    check_runtime()
    for doc in ("Quickstart.en.md","Install-Studio.ps1","Test-Station.ps1"):
        if digest(BIN/doc)!=digest(HERE/doc):
            raise ValueError(f"Stale release file: {doc}")
    with TemporaryDirectory(dir=output) as out:
        folder=Path(out)
        archive=folder/"release.zip"
        index=folder/"resource-checks.json"
        resource_checks(MOD/"Распаковка"/BUILD/"index.sqlite",index)
        hashes={}
        with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=5,strict_timestamps=False) as z:
            def add(path,dest):
                name=Path(dest).as_posix()
                if not name.isascii():raise ValueError("Non-ASCII release path: "+name)
                if name.startswith(unity.SITE) and unity.excluded(name):
                    return
                if any(term in name.lower() for term in ("new character","rouge","shinku","шинку","руж/")):raise ValueError(name)
                if path.is_symlink() or ".." in Path(dest).parts or name in hashes:raise ValueError(name)
                if path.suffix.lower() in (".log",".sav",".pdb",".pyc",".lnk",".tmp") or path.name in ("manager-settings.json","active.txt","library.json"):
                    raise ValueError(name)
                if path.suffix.lower() in runtime_audit.SKIP:return
                if name.startswith(unity.SITE) and name[len(unity.SITE):] in unity.ORIGINALS:
                    data=unity.transform(name[len(unity.SITE):],path.read_bytes())
                    hashes[name]=hashlib.sha256(data).hexdigest()
                    z.writestr(ROOT+"/"+name,data)
                elif name=="AnimationPlayer/StudioAnimation_Data/Managed/Assembly-CSharp.dll":
                    data=path.read_bytes()
                    if b"RSDS" in data:
                        start=data.index(b"RSDS")+24
                        end=data.index(b"\0",start)
                        if data.count(b"RSDS")!=1 or not data[start:end].endswith(b"Assembly-CSharp.pdb"):raise ValueError(name)
                        data=data[:start]+b"Assembly-CSharp.pdb".ljust(end-start,b"\0")+data[end:]
                    hashes[name]=hashlib.sha256(data).hexdigest()
                    z.writestr(ROOT+"/"+name,data)
                else:
                    hashes[name]=digest(path)
                    z.write(path,ROOT+"/"+name)
            for name in ("Planeptune Studio.exe","svs-lua.exe","Planeptune Studio.exe.config","svs-mod-manager.exe","SceneGpu.dll","local.svs.graphics-1.5.0.svsmod"):
                add(BIN/name,name)
            def english_doc(path,name):
                text=path.read_text("utf-8-sig")
                if name=="SDK/Scenarios/README.md":
                    text="# Battle scenarios · API 1\n\n[Workflow guide](Routes.en.md)\n\n"+text.split("## English",1)[1].strip()
                elif name=="SDK/Extensions/README.md":
                    text="# Catalog extensions\n\n## Quick start · API 2"+text.split("## Quick start · API 2",1)[1]
                    text=text.split("## Фильтры каталога",1)[0]+"## Catalog filters · API 1\n\n"+text[text.index("Copy the example into"):]
                text=re.sub(r"\[Русский\]\([^)]+\.ru\.md\) · ", "", text)
                out=folder/"docs"/name
                out.parent.mkdir(parents=True,exist_ok=True)
                out.write_text(text.rstrip()+"\n","utf8")
                add(out,name)
            for name in ("Quickstart.en.md","Test-Station.ps1","Install-Studio.ps1","SDK/Extensions/README.md",
                         "SDK/Extensions/Build.ps1","SDK/Extensions/StudioExtension.cs","SDK/Extensions/SelectionInspector.cs",
                         "SDK/Extensions/slaynu.svsext.json","SDK/Scenarios/README.md","SDK/Scenarios/second_wind.py","SDK/Scenarios/planeptune.py",
                         "SDK/Scenarios/quick_heal.py","SDK/Scenarios/Routes.en.md"):
                if name.endswith(".md"):english_doc(BIN/name,name)
                else:add(BIN/name,name)
            for folder_name in ("EditorRuntime","Editor","AnimationPlayer"):
                for file in sorted((BIN/folder_name).rglob("*")):
                    if file.is_file() and "__pycache__" not in file.parts:add(file,file.relative_to(BIN))
            warnings=[]
            runtime_audit.compare(hashes,lambda n:(BIN/n).read_bytes(),warnings)
            if warnings:
                print("Local build only:", *warnings)
            vendor=MOD.parent/"Мод SVS/build/unlimited-tools"
            for file in sorted(vendor.rglob("*")):
                rel=file.relative_to(vendor)
                if file.is_file() and not (BIN/"EditorRuntime/Lib/site-packages"/rel).is_file() and "__pycache__" not in rel.parts and rel.parts[0]!="bin" and file.name not in ("direct_url.json","RECORD"):
                    add(file,Path("EditorRuntime/Lib/site-packages")/rel)
            for file in sorted((HERE/"editor").iterdir()):
                if file.name.startswith(("test_","check_")):continue
                if file.suffix==".py":add(file,Path("Tools/ModManager")/file.relative_to(HERE))
            for name in ("Builder.cs","Rebirth.shader","studio_template.bundle","particle_template.bundle"):
                file=HERE/"editor/Rebirth"/name
                add(file,Path("Tools/ModManager")/file.relative_to(HERE))
            add(HERE/"fixtures/pack75.py","Tools/ModManager/fixtures/pack75.py")
            for rel in ("SDK/1.0.0/Core/supported-build.json","SDK/Runtime/cri_tables.py",
                        "SDK/Runtime/local.svs.extender-1.0.0.svsmod",
                        "SDK/Runtime/local.svs.heroes-1.2.0.svsmod",
                        "SDK/Runtime/"+LUA_PACKAGE):
                add((BIN if rel.startswith("SDK/Runtime/") else MOD)/rel,rel)
            for doc in sorted((HERE/"lua/SDK").iterdir()):
                if doc.name.endswith(".en.md"):english_doc(doc,"SDK/Lua/"+doc.name)
                elif doc.suffix in (".lua",".json") and not doc.name.endswith(".ru.lua"):add(doc,"SDK/Lua/"+doc.name)
            if any(name.lower().startswith("editorruntime/media/") for name in hashes):
                raise ValueError("Unexpected media files in the staged runtime")
            if external_media:
                if any(release_notices.media_binary(name) for name in hashes):
                    raise ValueError("External media build contains media binaries")
                marker=folder/"External.json"
                marker.write_bytes(release_notices.EXTERNAL_MEDIA)
                add(marker,"EditorRuntime/Media/External.json")
            else:
                for name,path in release_notices.media().items():
                    add(path,"EditorRuntime/Media/"+name)
            if not any(n.startswith("EditorRuntime/Lib/site-packages/zstandard/backend_c.") for n in hashes):
                raise ValueError("Missing embedded zstandard")
            add(index,"SDK/1.0.0/Core/resource-checks.json")
            add(HERE/"Guide.en.md","Guide.md")
            intro=folder/"README.md"
            intro.write_text("# Planeptune Studio 0.1 Beta · Windows x64\n\n[Installation and editor guide](Guide.md) · [First mod](Quickstart.en.md)\n","utf8")
            add(intro,"README.md")
            add(HERE/"Copy-Workspace.py","Copy-Workspace.py")
            notice=folder/"UnityPy-Studio.txt"
            notice.write_bytes(unity.DESCRIPTION.encode("utf8"))
            add(notice,unity.NOTICE)
            unity.check_subset(hashes)
            notices,documents=release_notices.rust()
            for name,content in documents.items():
                source=folder/name
                source.parent.mkdir(parents=True,exist_ok=True)
                source.write_bytes(content)
                add(source,name)
            doc=folder/"Rust.json"
            doc.write_text(json.dumps(notices,indent=2),"utf8")
            add(doc,"Notices/Rust.json")
            marker=folder/"Planeptune.portable"
            marker.write_text(BUILD,"ascii")
            add(marker,marker.name)
            z.writestr(ROOT+"/SHA256SUMS.txt","".join(f"{h}  {k}\n" for k,h in sorted(hashes.items())))
        with zipfile.ZipFile(archive) as check:
            if check.testzip():raise ValueError("ZIP CRC")
        value=digest(archive)
        os.replace(archive,target)
        target.with_suffix(".zip.sha256").write_text(value+"  "+target.name+"\n","utf-8")
        shutil.copyfile(HERE/"Install-Studio.ps1",output/"Install-Studio.ps1")
        shutil.copyfile(HERE/"Guide.en.md",target.with_suffix(".md"))
        with zipfile.ZipFile(target) as built:
            (output/"Quickstart.en.md").write_bytes(built.read(ROOT+"/Quickstart.en.md"))
        print(target,len(hashes),target.stat().st_size,index.stat().st_size,value)


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--external-media",action="store_true",help="Create a separate Core archive without FFmpeg binaries.")
    package(**vars(parser.parse_args()))
