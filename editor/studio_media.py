"""Indexed CRI assets, offline preview and content-addressed replacements."""
from pathlib import Path,PurePosixPath
import hashlib
import shutil
import os
import subprocess
import sys
import re
import wave
import tempfile
import json
from stand import RESOURCE_CACHE, PROJECTS,BUILD,MOD,export_folder
from catalog import sha
from editor_text import tr

QUERY="""select p.c,p.ordinal,p.inner_path,p.offset,p.stored,p.sha256,c.path
from cpk p join containers c on p.c=c.id """
sys.path.insert(0,str(MOD/"SDK/Runtime"))
from cri_tables import Cpk,build_cpk


def voice(a,cue,english):
    if not isinstance(cue,str) or not re.fullmatch("[0-9]{1,15}",cue) or not int(cue):
        raise ValueError(tr("Реплика без озвучки.","No voice for this line."))
    name=cue.zfill(15)+".hca"
    rows=list(a.db.execute(QUERY+"where p.inner_path like ?",("%/"+name,)))
    rows=[r for r in rows if "/Scenario/" in r[2] or "/Skit/" in r[2]]
    rows=[r for r in rows if "/Language/" not in r[2] or "/Language/EN/" in r[2]]
    if not english:rows=[r for r in rows if "/Language/" not in r[2]]
    if not rows:raise ValueError(tr("Запись не найдена в архивах игры.","Clip not found in game archives.")+" #"+cue)
    return max(rows,key=lambda r:("/Language/EN/" in r[2],"/Patch/" in r[2]))


def original(a,r):
    c,i,inner,offset,length,digest,source=r
    with (a.game/source).open("rb") as f:
        f.seek(offset)
        data=f.read(length)
    if len(data)!=length or hashlib.sha256(data).hexdigest()!=digest:raise ValueError("SHA-256 · "+inner)
    return data


def media_tool(name):
    """Use a single local installation. Never mix tools from different folders."""
    if name not in ("ffmpeg","ffprobe"):
        raise ValueError(name)
    selected=os.environ.get("SVS_EDITOR_MEDIA")
    if selected is not None:
        folders=[selected]
    else:
        folders=[str(MOD/"EditorRuntime"/"Media"),*os.environ.get("PATH","").split(os.pathsep)]
    for raw in folders:
        folder=Path(raw.strip().strip('"'))
        if not folder.is_absolute() or folder.drive.startswith("\\\\"):
            continue
        if all((folder/file).is_file() for file in ("ffmpeg.exe","ffprobe.exe")):
            return str(folder/(name+".exe"))
    raise ValueError(tr(
        "Для звука и видео укажите папку с ffmpeg.exe и ffprobe.exe в настройках путей. Перезапустите менеджер.",
        "Select the folder containing ffmpeg.exe and ffprobe.exe in path settings for audio and video. Restart the manager."))


def ffmpeg(args,data=None,*,cancel=None):
    tool=media_tool("ffmpeg")
    cmd=[tool,"-nostdin","-y","-hide_banner","-loglevel","error",*args]
    if cancel is None:
        result=subprocess.run(cmd,input=data,capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
        code,errors=result.returncode,result.stderr
    else:
        import time
        if data is not None:raise ValueError("Preview requires file input")
        with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                              stderr=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW) as child:
            deadline=time.monotonic()+120
            try:
                while True:
                    if cancel.is_set():raise InterruptedError("Preview cancelled")
                    if time.monotonic()>=deadline:raise TimeoutError("FFmpeg")
                    try:
                        _,errors=child.communicate(timeout=0.15)
                        code=child.returncode
                        break
                    except subprocess.TimeoutExpired:pass
            finally:
                if child.poll() is None:child.kill()
    if code:raise ValueError(errors.decode("utf-8","replace")[:320] or "FFmpeg")


def decode(data,folder):
    digest=hashlib.sha256(data).hexdigest()
    folder.mkdir(parents=True,exist_ok=True)
    target=folder/(digest+".wav")
    if not target.is_file():
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            path=Path(temp)/"preview.wav"
            ffmpeg(["-f","hca","-i","pipe:0","-c:a","pcm_s16le","-t","900",str(path)],data)
            with wave.open(str(path),"rb") as f:
                if not f.getnframes() or f.getsampwidth()!=2:raise ValueError("HCA")
            path.replace(target)
    with wave.open(str(target),"rb") as f:
        seconds=f.getnframes()/f.getframerate()
    return dict(path=str(target),seconds=round(seconds,3),sha=digest)


def entry(root,inner,key):
    if not isinstance(key,str) or not re.fullmatch("[a-f0-9]{64}",key):raise ValueError("SHA-256")
    path=root/"Assets"/(key+PurePosixPath(inner).suffix.lower())
    if not path.is_file() or sha(path)!=key:raise ValueError("SHA-256 · "+inner)
    return path


def project(root):
    path=root/"Media.svsmedia.json"
    doc=json.loads(path.read_bytes()) if path.is_file() else dict(format=1,build=BUILD,files={})
    if doc.get("format")!=1 or doc.get("build")!=BUILD or not isinstance(doc.get("files"),dict):raise ValueError(str(path))
    return path,doc


def catalog(a,files):
    rows=[]
    for r in a.db.execute(QUERY+"where p.inner_path like '%/Bgm/%.hca' or p.inner_path like '%.usm' order by p.inner_path"):
        inner=r[2]
        movie=inner.endswith(".usm")
        title=inner.split("/Movie/")[-1] if movie else PurePosixPath(inner).stem
        lang=inner.split("/Language/")[1].split("/")[0] if "/Language/" in inner else ""
        rows.append(dict(kind="movie" if movie else "music",title=("USM · " if movie else "BGM #")+title+" "+lang,
                         inner=inner,changed=inner in files))
    for asset, in a.db.execute("select distinct asset from aliases where asset like '%.acb.bytes' order by length(asset),asset"):
        rows.append(dict(kind="sfx",title=PurePosixPath(asset).name[:-10],inner=asset,changed=False))
    return dict(rows=rows,total=len(files))


def inspect_movie(file):
    probe=media_tool("ffprobe")
    with file.open("rb") as f:
        if f.read(4)!=b"CRID":raise ValueError("CRI USM")
    process=subprocess.run([probe,"-loglevel","error","-f","usm","-show_entries",
        "stream=codec_name,width,height,avg_frame_rate,duration","-of","json",str(file)],
        capture_output=True,timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)
    if process.returncode:raise ValueError("USM · "+process.stderr.decode("utf-8","replace")[:200])
    streams=json.loads(process.stdout)["streams"]
    if not streams or streams[0].get("codec_name") not in ("h264","mpeg1video"):raise ValueError("USM · H.264 / MPEG-1")
    return [(v.get("codec_name"),v.get("width"),v.get("height"),v.get("avg_frame_rate")) for v in streams]


def get_usm(a,r,folder):
    # Reuse an indexed extraction when present. Otherwise copy only the requested member.
    relative=a.db.execute("select output from cpk where c=? and ordinal=?",r[:2]).fetchone()[0]
    existing=RESOURCE_CACHE/relative
    if existing.is_file() and sha(existing)==r[5]:return existing
    folder.mkdir(parents=True,exist_ok=True)
    file=folder/(r[5]+".usm")
    if not file.exists() or sha(file)!=r[5]:
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            path=Path(temp)/"source.usm"
            with (a.game/r[6]).open("rb") as src,path.open("wb") as out:
                src.seek(r[3])
                remaining=r[4]
                while remaining:
                    data=src.read(min(1024**2,remaining))
                    if not data:raise ValueError(r[2])
                    out.write(data)
                    remaining-=len(data)
            if sha(path)!=r[5]:raise ValueError(r[2])
            path.replace(file)
    return file


def movie(a,r,root,request,path,doc):
    inner=r[2]
    action=request["cmd"]
    cache=root/"Preview"
    files=doc["files"]
    if action=="play":
        changed=inner in files and not request.get("original")
        key=files[inner] if changed else r[5]
        file=entry(root,inner,key) if changed else get_usm(a,r,cache)
        inspect_movie(file)
        cache.mkdir(parents=True,exist_ok=True)
        target=cache/(key+".mp4")
        if not target.is_file():
            with tempfile.TemporaryDirectory(dir=cache) as temp:
                mp4=Path(temp)/"preview.mp4"
                ffmpeg(["-fflags","+genpts","-f","usm","-i",str(file),"-map","0:v:0","-map","0:a:0?",
                    "-vf","scale=960:-2","-c:v","libx264","-threads","4","-preset","ultrafast","-crf","20",
                    "-pix_fmt","yuv420p","-c:a","aac","-b:a","160k","-movflags","+faststart",str(mp4)])
                mp4.replace(target)
        return dict(path=str(target),inner=inner,changed=changed,sha=key)
    if action=="import":
        source=Path(request["path"])
        if not source.is_file() or source.stat().st_size>1024**3:raise ValueError(tr("USM · 1 ГБ","USM · 1 GB"))
        original_file=get_usm(a,r,cache)
        target_format=inspect_movie(original_file)
        root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as temp:
            with source.open("rb") as f:raw=f.read(4)==b"CRID"
            if not raw:
                from movie_encode import encode
                source=encode(source,original_file,Path(temp),target_format[0][0],(media_tool("ffmpeg"),media_tool("ffprobe")))
            if inspect_movie(source)!=target_format:
                raise ValueError(tr("Не совпадают кодек, размер кадра, частота или звуковые дорожки.",
                                    "Codec, resolution, frame rate or audio tracks do not match."))
            key=sha(source)
            dest=root/"Assets"/(key+".usm")
            if key==r[5]:files.pop(inner,None)
            else:
                from resource_pool import publish
                publish(dest,source)
                files[inner]=key
    elif action=="reset":files.pop(inner,None)
    else:raise ValueError(action)
    from editor import atomic,json_bytes
    atomic(path,json_bytes(doc))
    return dict(inner=inner,changed=inner in files,total=len(files),path=str(path))


def export(a,bin_dir,root,files,output):
    import mmap
    import zipfile
    import contextlib
    from editor import cli,json_bytes
    if not files:raise ValueError(tr("Сначала назначьте замену.","Assign a replacement first."))
    folder=output or export_folder(root/"Экспорт","Media")
    folder.mkdir(parents=True,exist_ok=True)
    ident="local.svs.studio.media"
    archive=folder/(ident+"-1.0.0.svsmod")
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        cpk=Path(temp)/"media.cpk"
        template=a.game/a.db.execute("select path from containers where path like '%/EVENT.CPK'").fetchone()[0]
        with contextlib.ExitStack() as stack:
            entries={}
            for inner,key in files.items():
                row=a.db.execute(QUERY+"where p.inner_path=?",(inner,)).fetchone()
                if not row or not inner.endswith((".hca",".usm")):raise ValueError(inner)
                stream=stack.enter_context(entry(root,inner,key).open("rb"))
                entries[inner]=stack.enter_context(mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ))
            if sum(map(len,entries.values()))>2000*1024**2:raise ValueError(tr("CPK · 2000 МБ","CPK · 2000 MB"))
            build_cpk(cpk,entries,template)
        check=Cpk(cpk)
        if set(check.entries)!=set(files):raise ValueError("CPK")
        with cpk.open("rb") as stream:
            for k,(offset,size,raw) in check.entries.items():
                stream.seek(offset)
                h=hashlib.sha256()
                while size:
                    block=stream.read(min(size,1024**2))
                    if not block:raise ValueError("CPK")
                    h.update(block)
                    size-=len(block)
                if h.hexdigest()!=files[k]:raise ValueError(k)
        routes=Path(temp)/"paths.json"
        routes.write_bytes(json_bytes(sorted(files)))
        payload={"StudioMedia.dll":bin_dir/"Editor"/"StudioMedia.dll","Resources/media.cpk":cpk,"Resources/paths.json":routes}
        prefix="BepInEx/plugins/StudioMedia/"
        manifest=dict(format=1,id=ident,version="1.0.0",game_build=BUILD,sdk_api=1,dependencies=[],conflicts=[],
            files=[dict(path=prefix+k,size=v.stat().st_size,sha256=sha(v),kind="plugin" if k.endswith(".dll") else "resource") for k,v in payload.items()])
        tmp=Path(temp)/archive.name
        with zipfile.ZipFile(tmp,"w") as z:
            def info(name):
                i=zipfile.ZipInfo(name)
                i.create_system=0
                i.external_attr=0x20
                return i
            z.writestr(info("manifest.json"),json_bytes(manifest))
            for k,v in payload.items():
                with v.open("rb") as src,z.open(info("payload/"+prefix+k),"w") as out:
                    shutil.copyfileobj(src,out,1024**2)
        cli(bin_dir,"verify",tmp)
        if not archive.is_file() or sha(archive)!=sha(tmp):tmp.replace(archive)
    return dict(path=str(archive),total=len(files))


def command(a,bin_dir,request,projects=PROJECTS,output=None):
    from editor import atomic,json_bytes
    root=projects/"Media"
    path,doc=project(root)
    files=doc["files"]
    action=request["cmd"]
    if action=="export":return export(a,bin_dir,root,files,output)
    if action=="catalog":return catalog(a,files)
    if request.get("inner"):
        inner=request["inner"]
        if inner.endswith(".acb.bytes"):
            from sound_banks import read
            clips=read(a,inner)
            if action=="bank":return dict(clips=[dict(id=k,title=v[0]) for k,v in clips.items()])
            if action!="play" or request.get("clip") not in clips:raise ValueError("AWB")
            return decode(clips[request["clip"]][1],root/"Preview")
        r=a.db.execute(QUERY+"where p.inner_path=?",(inner,)).fetchone()
        if not r:raise ValueError("CPK")
        if inner.endswith(".usm"):return movie(a,r,root,request,path,doc)
    else:r=voice(a,request["voice"],request.get("english",False))
    inner=r[2]
    base=dict(inner=inner,total=len(files),changed=inner in files)
    cache=root/"Preview"
    if action=="info":return base
    if action=="play":
        data=entry(root,inner,files[inner]).read_bytes() if inner in files and not request.get("original") else original(a,r)
        return dict(base,**decode(data,cache))
    if action=="import":
        source=Path(request["path"])
        if not source.is_file() or not 0<source.stat().st_size<=32*1024**2:raise ValueError(tr("HCA · 32 МБ","HCA · 32 MB"))
        data=source.read_bytes()
        if bytes(b&127 for b in data[:4])!=b"HCA\0":raise ValueError("HCA")
        clip=decode(data,cache)
        key=clip["sha"]
        dest=root/"Assets"/(key+".hca")
        from resource_pool import publish
        publish(dest,data)
        if key==r[5]:files.pop(inner,None)
        else:files[inner]=key
    elif action=="reset":files.pop(inner,None)
    else:raise ValueError(action)
    atomic(path,json_bytes(doc))
    return dict(inner=inner,changed=inner in files,total=len(files),path=str(path))
