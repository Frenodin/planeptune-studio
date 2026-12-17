"""Source-specific levels and safe native skill bindings for Switch heroes."""
from hero_progression import STATS,POWER,require,native,validate

OWNERS={1:1,**{j:j-9 for j in range(11,18)}}


def tables(source,paths):
    if source.game==18:
        from svs_switch import DB,LEVELS
        source.preload([DB,LEVELS])
        for file in (DB,LEVELS):
            for path,ref in source.open(file).container.items():
                name=path.rsplit("/",1)[-1].split(".")[0]
                if name in ("DbSkill","DbUnlock","DbCharaPlayer") or name.startswith("DbCharaLevelUp_"):
                    paths[name]=path
                    yield name,ref.deref().read_typetree()["datas_"]
    else:
        import UnityPy
        from unlimited_switch import DB
        # A patch can contain one table only. Resolve each named asset separately.
        paths["DbCharaPlayer"]=source.files[DB].relative_to(source.root).as_posix()
        yield "DbCharaPlayer",source.data(DB,"DbCharaPlayer")[1]
        for tag in ("DbCharaLevelUp","DbUnlock","DbSkill"):
            for i in range(100,int(source.version.replace(".",""))+1):
                suffix="" if i==100 else str(i)
                patch="" if i==100 else "__patch_"+str(i)
                file=source.root/"Data/StreamingAssets/aa"/("Switch"+suffix)/("database_char_"+tag.lower()+"__qual_high"+patch+"_assets_all.bundle")
                if not file.exists():continue
                require(file.resolve().is_relative_to(source.root) and 0<file.stat().st_size<=64<<20,tag)
                env=UnityPy.load(str(file))
                for obj in env.objects:
                    if obj.type.name!="MonoBehaviour":continue
                    name=obj.peek_name()
                    if not name or not name.startswith(tag+"_") or name[-5:] not in {f"{j:05}" for j in OWNERS}:continue
                    paths[name]=file.relative_to(source.root).as_posix()
                    yield name,obj.read_typetree()["datas_"]


def build(source,assets,i):
    switch=source.game==18
    owner=i if switch else OWNERS.get(i)
    require(owner in range(1,9),"SvS prototype")
    if not hasattr(source,"growth_tables"):
        paths={}
        source.growth_tables=dict(tables(source,paths)),paths
    data,paths=source.growth_tables
    suffix=f"_{i:05}"
    used={}
    def table(key):
        name=key if key=="DbCharaPlayer" or switch and key!="DbCharaLevelUp" else key+suffix
        require(name in data,name)
        used[key]=paths[name]
        return data[name]
    row,=[r for r in table("DbCharaPlayer") if r["id_"]==i]
    target,=[p for p in assets.rows("DbCharaPlayer")[1] if p["id_"]==owner]
    field="UniqueName_" if switch else "unique_name_"
    require(row["status_table_id_"]==i and target["extend"]["UniqueName_"]==row["extend"][field],"DbCharaPlayer")
    curves=[]
    for level,g in enumerate(table("DbCharaLevelUp"),1):
        require(g["id_"]==level,"DbCharaLevelUp")
        curves.append([g["exp_"]]+[g["param_"][k+"_"] for k in STATS])
    skills=native(assets,owner)
    attacks={r["id_"]:r for r in table("DbSkill")}
    entries=[]
    skipped=[]
    seen=set()
    for grant in table("DbUnlock"):
        if grant["type_"]!=0 or grant["key_chara_id_"]!=i:continue
        src=grant["data_id_"]
        r=attacks.get(src)
        name=(r if switch and r else grant)["extend"][field]
        found=[(v,k) for v,k in skills.values() if name and v["extend"]["UniqueName_"]==name]
        if not r or len(found)!=1 or found[0][1] in seen:
            skipped.append(dict(source=src,name=name,reason="match"))
            continue
        v,key=found[0]
        kind=v["skill_type_"]
        if kind not in range(5) or r["skill_type_"]!=kind or not 1<=grant["key_level_"]<=99:
            skipped.append(dict(source=src,name=name,reason="type"))
            continue
        if switch and any(r[k]!=v[k] for k in POWER):
            skipped.append(dict(source=src,name=name,reason="power"))
            continue
        seen.add(key)
        entries.append(dict(source=src,target=v["id_"],kind=kind,name=name,unlock=key,
                            level=grant["key_level_"],power=[v[k] for k in POWER]))
    result=dict(game=source.game,owner=owner,sourceOwner=i,paths=used,level=row["level_"],
                stats={k:row["param_"][k+"_"] for k in STATS},levels=curves,skills=entries,skipped=skipped)
    validate(assets,owner,result)
    return result
