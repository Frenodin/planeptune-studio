"""First-run resource index for a local, verified Steam install. No unpacked client."""
from contextlib import closing,contextmanager,ExitStack
import gc,hashlib,json,os,sqlite3,sys,time,re,shutil
from pathlib import Path
from stand import RESOURCE_CACHE, MOD,BUILD,DATA
from editor_text import tr

ROOT=RESOURCE_CACHE
CHECKS=MOD/"SDK/1.0.0/Core/resource-checks.json"
building=False
_stage_index=None
_session=os.environ.get("SVS_CATALOG_SESSION","")
if not re.fullmatch("[0-9a-f]{32}",_session):_session=""

def _session_file(ext):
    return ROOT/("search-"+_session+ext)

def check_cancelled():
    if _session and _session_file(".cancel").exists():
        raise InterruptedError(tr("Подготовка каталога отменена.","Catalog preparation cancelled."))

def current_index():
    return _stage_index or ROOT/"index.sqlite"

def _search_job(job):
    name=job[3].name
    return name in {"database_object_assets_all.bundle","database_object_en_assets_all.bundle",
           "database_string__platform_pc_assets_all.bundle","database_string_en_assets_all.bundle",
           "database_object__platform_pc_assets_all.bundle"} or bool(re.fullmatch(r"addcont\d+_database_assets_all\.bundle",name))

def _publish_search(game,jobs,db=None,previous=None,reuse=None):
    """Make search usable before images, scenes or geometry are ready."""
    from catalog import GameAssets
    from catalog_names import search_records
    early={}
    selected=[job for job in jobs if _search_job(job)]
    source=json.dumps([(rel,sha) for _,rel,sha,_ in selected])
    payload=None
    for cache in (db,previous):
        if cache is None:continue
        if not cache.execute("select 1 from sqlite_master where type='table' and name='quick_search'").fetchone():continue
        row=cache.execute("select records from quick_search where source=?",(source,)).fetchone()
        if row:
            payload=row[0]
            break
    if payload is None:
        with closing(sqlite3.connect(":memory:")) as mem:
            mem.executescript(SCHEMA)
            for job in selected:
                check_cancelled()
                c=job[0]
                if db is not None and db.execute("select 1 from containers where id=?",(c,)).fetchone():
                    data=_cached_rows(db,job,(c,job[1]))
                elif reuse and c in reuse:data=_cached_rows(previous,job,reuse[c])
                else:
                    data=_read_container(job)
                    early[c]=data
                _insert(mem,*data)
            payload=json.dumps(list(search_records(GameAssets(game,mem))),ensure_ascii=False)
    if db is not None:
        db.execute("create table if not exists quick_search(source text primary key,records text)")
        db.execute("insert or replace into quick_search values(?,?)",(source,payload))
        db.commit()
    check_cancelled()
    temp=_session_file(".tmp")
    temp.write_text(payload,"utf-8")
    os.replace(temp,_session_file(".json"))
    return early

def _insert(db,container,tables):
    for table,rows in tables.items():
        if rows:
            marks=",".join("?"*len(rows[0]))
            db.executemany("insert into "+table+" values("+marks+")",rows)
    db.execute("insert into containers values(?,?,?,?,?)",container)

VERSION=3
SCHEMA="""
create table if not exists containers(id integer primary key,path text unique,family text,sha256 text,status text);
create table if not exists members(c integer,member integer,name text,output text,nbytes integer,sha256 text,primary key(c,member));
create table if not exists externals(c integer,member integer,file_id integer,path text,guid text,kind integer,primary key(c,member,file_id));
create table if not exists aliases(c integer,member integer,asset text,file_id integer,path_id integer);
create table if not exists objects(c integer,member integer,path_id integer,class_id integer,type text,name text,offset integer,size integer,primary key(c,member,path_id));
create table if not exists cpk(c integer,ordinal integer,entry_id integer,inner_path text,offset integer,stored integer,unpacked integer,output text,sha256 text,primary key(c,ordinal));
"""
def file_hash(stream,count):
    h=hashlib.sha256()
    while count:
        if count>1024**2:check_cancelled()
        v=stream.read(min(1024**2,count))
        if not v:raise EOFError("CPK")
        h.update(v)
        count-=len(v)
    return h.hexdigest()

def audio(db,c,path):
    from studio_media import Cpk
    with path.open("rb") as f:
        for i,(name,(pos,length,raw)) in enumerate(Cpk(path).entries.items()):
            f.seek(pos)
            h=file_hash(f,length)
            db.execute("insert into cpk values(?,?,?,?,?,?,?,?,?)",(c,i,i,name,pos,length,raw,"CPK/"+h,h))

def unity(db,c,path):
    import UnityPy
    from UnityPy.files.SerializedFile import SerializedFile
    # UnityPy readers can outlive a batch through reference cycles. Own the input
    # stream here so Windows releases the file even on a failed or cancelled scan.
    with path.open("rb") as stream:
        env=UnityPy.load(stream)
        _members(db,c,path,env,SerializedFile)

def _members(db,c,path,env,SerializedFile):
    outer,=env.files.values()
    files={path.name:outer} if isinstance(outer,SerializedFile) else outer.files
    for i,(name,item) in enumerate(files.items()):
        reader=getattr(item,"reader",item)
        data=reader.view if hasattr(reader,"view") else reader.bytes
        db.execute("insert into members values(?,?,?,?,?,?)",(c,i,name,f"Unity/{c}/{i}/"+Path(name).name,len(data),hashlib.sha256(data).hexdigest()))
        if not isinstance(item,SerializedFile):continue
        db.executemany("insert into externals values(?,?,?,?,?,?)",((c,i,k,x.path,bytes(x.guid).hex(),x.type) for k,x in enumerate(item.externals,1)))
        ab=item.assetbundle
        used=set()
        if ab:
            for key,entry in ab.m_Container:
                ref=entry.asset
                db.execute("insert into aliases values(?,?,?,?,?)",(c,i,key,ref.m_FileID,ref.m_PathID))
                if not ref.m_FileID:used.add(ref.m_PathID)
        for obj in item.objects.values():
            if obj.type.name!="Material" and obj.path_id not in used:continue
            try:label=obj.peek_name()
            except Exception:label=None
            db.execute("insert into objects values(?,?,?,?,?,?,?,?)",(c,i,obj.path_id,obj.class_id,obj.type.name,label,obj.byte_start,obj.byte_size))

def progress(message):
    try:
        (ROOT/"preparing.txt").write_text(message,"utf8")
    except PermissionError:
        # A concurrent older window may briefly hold the progress file for reading.
        # The next progress tick will replace it. The index is independent.
        pass

def _read_container(job):
    """Workers return only rows, never Unity objects or the uncompressed asset data."""
    from catalog import sha,supported_variant,unknown_bundle
    c,rel,expected,path=job
    check_cancelled()
    actual=sha(path)
    if actual!=expected and not supported_variant(rel,expected,actual):
        raise unknown_bundle(rel,actual)
    cpk=path.suffix.lower()==".cpk"
    with closing(sqlite3.connect(":memory:")) as mem:
        mem.executescript(SCHEMA)
        (audio if cpk else unity)(mem,c,path)
        tables=("cpk",) if cpk else ("members","externals","aliases","objects")
        rows={t:mem.execute("select * from "+t).fetchall() for t in tables}
    if c%12==0 or path.stat().st_size>32000000:gc.collect()
    return (c,rel,"CPK" if cpk else "Unity",actual,"ok"),rows

def _bake_atlas(kind,game,target,stage_index):
    # The parent owns first-run.lock and has committed the verified index.
    # A portrait worker must never try to acquire that same lock recursively.
    global building,_stage_index
    prior,previous=building,_stage_index
    building=True
    _stage_index=stage_index
    try:
        if kind=="enemy-portraits.png":
            import enemy_portraits as module
        elif kind=="weapon-portraits.png":
            import weapon_portraits as module
        else:raise ValueError(kind)
        module.bake(game,target,cancel=check_cancelled)
    finally:building,_stage_index=prior,previous

def _workers():
    # Bound simultaneous Unity readers. Keep a serial path on small machines.
    return max(1,min(3,(os.cpu_count() or 2)//2))

def _read_ordered(pending,workers):
    if workers==1:
        yield from map(_read_container,pending)
        return
    from concurrent.futures import ProcessPoolExecutor
    from collections import deque
    import multiprocessing
    with ProcessPoolExecutor(workers,mp_context=multiprocessing.get_context("spawn")) as pool:
        active=deque()
        for job in pending:
            if job[3].stat().st_size>32000000:
                # Large bundles may require several times their compressed size in RAM.
                while active:yield active.popleft().result()
                yield _read_container(job)
            else:
                active.append(pool.submit(_read_container,job))
                if len(active)>=2*workers:yield active.popleft().result()
        while active:yield active.popleft().result()

def _cached_rows(old,job,source):
    """Container numbers are positions in the manifest, not stable identifiers."""
    c,rel,expected,path=job
    before,old_rel=source
    cpk=path.suffix.lower()==".cpk"
    rows={}
    for table in (("cpk",) if cpk else ("members","externals","aliases","objects")):
        batch=[]
        for row in old.execute("select * from "+table+" where c=? order by rowid",(before,)):
            if table=="members":
                _,member,name,output,size,digest=row
                if name==Path(old_rel).name:name=path.name
                batch.append((c,member,name,f"Unity/{c}/{member}/"+Path(name).name,size,digest))
            else:batch.append((c,*row[1:]))
        rows[table]=batch
    return (c,rel,"CPK" if cpk else "Unity",expected,"ok"),rows

def index(game,checks,key,staged=False,previous=None,reuse=None):
    reuse=reuse or {}
    tmp=ROOT/("build-"+key+".sqlite")
    with closing(sqlite3.connect(tmp)) as db:
        db.executescript(SCHEMA)
        found=0
        jobs=[]
        pending=[]
        root=game.resolve()
        for c,(rel,expected) in enumerate(checks,1):
            path=game/rel
            if not path.is_file() and rel.lower().startswith("dlc/"):continue
            if not path.resolve().is_relative_to(root):raise ValueError(rel)
            found+=1
            jobs.append((c,rel,expected,path))
            if db.execute("select 1 from containers where id=?",(c,)).fetchone():continue
            pending.append(jobs[-1])
        early=_publish_search(game,jobs,db,previous,reuse) if _session else {}
        missing=[job for job in pending if job[0] not in early and job[0] not in reuse]
        work=_read_ordered(missing,_workers())
        # A single writer preserves the original member order and atomic restart points.
        with db,closing(work):
            for n,job in enumerate(pending,1):
                check_cancelled()
                if job[0] in reuse:container,tables=_cached_rows(previous,job,reuse[job[0]])
                elif job[0] in early:container,tables=early[job[0]]
                else:container,tables=next(work)
                if container[0]!=job[0]:raise ValueError("Container order")
                c,rel,family,_,_=container
                if n%20==1 or family=="CPK":progress(f"{c}/{len(checks)} · {Path(rel).name}")
                _insert(db,container,tables)
                if n%32==0:db.commit()
        if found!=db.execute("select count(*) from containers").fetchone()[0]:raise ValueError("DLC")
        db.executescript("""create index if not exists asset_alias on aliases(asset);
          create index if not exists alias_container on aliases(c);
          create index if not exists member_name on members(name);
          create index if not exists object_type_name on objects(type,name);
          create index if not exists asset_id on aliases(path_id);""")
        if db.execute("pragma integrity_check").fetchone()[0]!="ok":raise ValueError("SQLite")
    check_cancelled()
    if staged:return tmp
    os.replace(tmp,ROOT/"index.sqlite")

@contextmanager
def lock():
    import msvcrt
    with (ROOT/"first-run.lock").open("a+b") as f:
        for _ in range(3600):
            check_cancelled()
            try:
                f.seek(0)
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
                break
            except OSError:time.sleep(.5)
        else:raise TimeoutError(str(ROOT))
        try:yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)

_OUTPUTS=("index.sqlite","enemy-portraits.png","weapon-portraits.png","local.json")

def _restore_publication():
    record=ROOT/"publishing.json"
    if not record.is_file():return
    previous=json.loads(record.read_bytes())
    for name in _OUTPUTS:
        backup=ROOT/("old-"+name)
        if name in previous:
            if backup.exists():os.replace(backup,ROOT/name)
        else:(ROOT/name).unlink(missing_ok=True)
    record.unlink()

def _publish(stages):
    # Keep old files available while building. Recover an interrupted commit under lock.
    record=ROOT/"publishing.json"
    old=[name for name in _OUTPUTS if (ROOT/name).is_file()]
    for name in old:shutil.copyfile(ROOT/name,ROOT/("old-"+name))
    temp=record.with_suffix(".tmp")
    temp.write_text(json.dumps(old),"utf-8")
    check_cancelled()
    os.replace(temp,record)
    try:
        for name in _OUTPUTS:os.replace(stages[name],ROOT/name)
        record.unlink()
    except BaseException:
        _restore_publication()
        raise
    for name in old:(ROOT/("old-"+name)).unlink(missing_ok=True)

def _inventory(game,checks):
    files={}
    for rel,_ in checks:
        try:s=(game/rel).stat()
        except FileNotFoundError:
            if rel.lower().startswith("dlc/"):continue
            raise
        files[rel]=[s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_ino]
    return files

def _previous(stack,state):
    path=ROOT/"index.sqlite"
    try:
        if state.get("version")!=VERSION or path.stat().st_size!=state["index.sqlite"]:return None
        from catalog import sha
        if sha(path)!=state.get("indexDigest"):return None
        db=stack.enter_context(closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)))
        if db.execute("pragma quick_check").fetchall()==[("ok",)]:return db
    except (OSError,KeyError,sqlite3.Error):pass
    return None

def _reuse_plan(game,checks,files,state,old):
    from catalog import sha,LOCALIZED_TALK,STOCK,supported_variant,unknown_bundle
    by_hash={}
    known={}
    if old is not None:
        for c,rel,family,expected in old.execute("select id,path,family,sha256 from containers where status='ok'"):
            actual=state.get("localized",{}).get(rel,expected)
            by_hash[family,actual]=(c,rel)
            known[rel]=actual
    reuse={}
    localized={}
    root=game.resolve()
    for c,(rel,expected) in enumerate(checks,1):
        if rel not in files:continue
        family="CPK" if rel.lower().endswith(".cpk") else "Unity"
        if rel not in LOCALIZED_TALK and rel not in STOCK and (family,expected) not in by_hash:continue
        if rel in known and files[rel]==state.get("files",{}).get(rel):
            actual=known[rel]
        else:
            check_cancelled()
            path=game/rel
            if not path.resolve().is_relative_to(root):raise ValueError(rel)
            actual=sha(path)
        if actual!=expected:
            if not supported_variant(rel,expected,actual):
                raise unknown_bundle(rel,actual)
            localized[rel]=actual
        source=by_hash.get((family,actual))
        if source:reuse[c]=source
    return reuse,localized

def _atlas_key(checks,files):
    # Only skip dependencies known to be unrelated to either portrait renderer.
    inputs=[(r,h) for r,h in checks if r in files and not r.lower().endswith(".cpk")
            and not Path(r).name.startswith(("event_scenario_","event_talk_"))]
    return hashlib.sha256(json.dumps(inputs).encode()).hexdigest()

def _prepare_atlases(game,stage_index,stages,state,old):
    from catalog import sha
    if old.get("atlasKey")==state["atlasKey"]:
        try:
            if all(sha(ROOT/name)==old["images"][name] for name in stages):
                for name,target in stages.items():shutil.copyfile(ROOT/name,target)
                return
        except (KeyError,OSError,TypeError):pass
    progress(" + ".join(stages))
    if _workers()==1:
        for name,stage in stages.items():_bake_atlas(name,game,stage,stage_index)
    else:
        from concurrent.futures import ProcessPoolExecutor
        import multiprocessing
        with ProcessPoolExecutor(2,mp_context=multiprocessing.get_context("spawn")) as pool:
            work=[pool.submit(_bake_atlas,name,game,stage,stage_index) for name,stage in stages.items()]
            for task in work:task.result()

def ensure(game):
    global building
    if building:return
    from catalog import sha
    stamp=ROOT/"local.json"
    def snapshot():
        raw=CHECKS.read_bytes()
        checks=json.loads(raw)
        files=_inventory(game,checks)
        key=hashlib.sha256(raw+json.dumps([VERSION,str(game.resolve()),files]).encode()).hexdigest()[:20]
        return checks,files,key
    def saved():
        try:
            result=json.loads(stamp.read_bytes())
            if isinstance(result,dict):return result
        except (OSError,ValueError):pass
        return {}
    def ready(state,key):
        try:
            return (state.get("key")==key and not (ROOT/"publishing.json").exists()
                    and all((ROOT/k).stat().st_size==state[k] for k in _OUTPUTS[:-1]))
        except (OSError,KeyError,TypeError):return False
    if ready(saved(),snapshot()[2]):return
    ROOT.mkdir(exist_ok=True,parents=True)
    with lock():
        _restore_publication()
        checks,files,key=snapshot()
        old=saved()
        if ready(old,key):return
        building=True
        try:
            progress(tr("Чтение имён и ID…","Reading names and IDs…"))
            with ExitStack() as stack:
                previous=_previous(stack,old)
                reuse,localized=_reuse_plan(game,checks,files,old,previous)
                # Bind the search cache, atlas keys and export metadata to the
                # installed bytes, even if the release manifest used a translation.
                checks=[(rel,localized.get(rel,digest)) for rel,digest in checks]
                stage_index=index(game,checks,key,staged=True,previous=previous,reuse=reuse)
            state={"version":VERSION,"key":key,"index.sqlite":stage_index.stat().st_size,
                   "indexDigest":sha(stage_index),"files":files,"localized":localized,
                   "reused":len(reuse),"atlasKey":_atlas_key(checks,files)}
            stages={name:ROOT/("building-"+name) for name in _OUTPUTS[1:3]}
            _prepare_atlases(game,stage_index,stages,state,old)
            state["images"]={name:sha(stage) for name,stage in stages.items()}
            for name,stage in stages.items():state[name]=stage.stat().st_size
            if snapshot()[2]!=key:
                raise ValueError(tr("Файлы игры изменились. Повторите индексацию.","Game files changed. Retry indexing."))
            temp=stamp.with_suffix(".tmp")
            temp.write_text(json.dumps(state),"utf8")
            _publish({**stages,"index.sqlite":stage_index,"local.json":temp})
        finally:
            building=False
            (ROOT/"preparing.txt").unlink(missing_ok=True)
